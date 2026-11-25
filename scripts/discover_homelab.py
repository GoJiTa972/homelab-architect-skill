#!/usr/bin/env python3
"""
Cross-platform, 100% read-only Homelab Discovery CLI for the homelab-architect skill.
Uses ONLY Python 3 standard library modules so it works with `uv run`, `python3`, or `python`
across Windows, Linux, and macOS with zero pip dependencies.

Subcommands:
  - host      : Inspect CPU, GPU, physical RAM, virtual memory/pagefile/swap, power plan, and .wslconfig
  - storage   : Inspect physical disks, logical volumes/mounts, storage pools (DrivePool/ZFS/MergerFS/Btrfs/mdadm), junctions, and mounted SMB/NFS NAS shares
  - services  : Inspect running Docker containers, Compose projects, and native homelab/media/backup processes & services
  - network   : Inspect local NIC IPs (detecting Dual-IP split tunneling), gateways, ~/.ssh/config hosts, and LAN neighbors
                (uses `nmap -sn` if installed; otherwise falls back to native `arp -a` / `ip neigh` / `Get-NetNeighbor` + ping sweep)
  - remote    : Discover services & storage on remote NAS/servers from a laptop/workstation (agentless TCP service port probing
                for Synology/TrueNAS/Unraid/Proxmox/*Arr/Plex/Jellyfin/HomeAssistant + optional read-only SSH inventory)
  - full      : Execute all discovery modules and write a consolidated JSON report
"""

import argparse
import concurrent.futures
import datetime
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def run_cmd(cmd: List[str], timeout: int = 15) -> Dict[str, Any]:
    """Run a read-only external command safely with a strict timeout."""
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
        }
    except FileNotFoundError:
        return {"ok": False, "returncode": -1, "stdout": "", "stderr": f"Command not found: {cmd[0]}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "returncode": -2, "stdout": "", "stderr": f"Command timed out after {timeout}s: {' '.join(cmd)}"}
    except Exception as exc:
        return {"ok": False, "returncode": -3, "stdout": "", "stderr": str(exc)}


def run_powershell_json(ps_script: str, timeout: int = 20) -> Any:
    """Execute a read-only PowerShell snippet on Windows and parse its JSON output."""
    wrapped = (
        "$ErrorActionPreference='SilentlyContinue'; "
        f"$res = & {{ {ps_script} }}; "
        "if ($null -ne $res) { $res | ConvertTo-Json -Depth 4 -Compress }"
    )
    res = run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", wrapped], timeout=timeout)
    if not res["ok"] or not res["stdout"]:
        return None
    try:
        return json.loads(res["stdout"])
    except json.JSONDecodeError:
        return res["stdout"]


def discover_host() -> Dict[str, Any]:
    """Discover host OS, CPU, GPU, RAM, pagefile/swap/commit limits, and WSL2 config."""
    sys_name = platform.system()
    info: Dict[str, Any] = {
        "hostname": socket.gethostname(),
        "os": {
            "system": sys_name,
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
        },
        "cpu": {},
        "gpus": [],
        "memory": {},
        "virtualization": {},
        "errors": [],
    }

    # Check ~/.wslconfig on Windows
    wslconfig_path = Path.home() / ".wslconfig"
    if wslconfig_path.is_file():
        try:
            info["virtualization"]["wslconfig_path"] = str(wslconfig_path)
            info["virtualization"]["wslconfig_content"] = wslconfig_path.read_text(encoding="utf-8", errors="replace").strip()
        except Exception as exc:
            info["errors"].append(f"Failed reading .wslconfig: {exc}")

    if sys_name == "Windows":
        ps = r"""
        $os = Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, TotalVisibleMemorySize, FreePhysicalMemory, TotalVirtualMemorySize, FreeVirtualMemory
        $cpu = Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed
        $gpu = Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, AdapterRAM
        $pf = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management' | Select-Object PagingFiles
        [PSCustomObject]@{ OS=$os; CPU=$cpu; GPU=$gpu; Pagefile=$pf.PagingFiles }
        """
        data = run_powershell_json(ps)
        if isinstance(data, dict):
            os_d = data.get("OS") or {}
            info["cpu"] = data.get("CPU") or {}
            gpus = data.get("GPU")
            if isinstance(gpus, dict):
                gpus = [gpus]
            info["gpus"] = gpus or []
            total_ram_kb = os_d.get("TotalVisibleMemorySize") or 0
            free_ram_kb = os_d.get("FreePhysicalMemory") or 0
            total_commit_kb = os_d.get("TotalVirtualMemorySize") or 0
            free_commit_kb = os_d.get("FreeVirtualMemory") or 0
            info["memory"] = {
                "physical_total_gb": round(total_ram_kb / (1024 * 1024), 2) if total_ram_kb else None,
                "physical_free_gb": round(free_ram_kb / (1024 * 1024), 2) if free_ram_kb else None,
                "commit_limit_total_gb": round(total_commit_kb / (1024 * 1024), 2) if total_commit_kb else None,
                "commit_limit_free_gb": round(free_commit_kb / (1024 * 1024), 2) if free_commit_kb else None,
                "paging_files_registry": data.get("Pagefile"),
            }
        else:
            info["errors"].append("Could not query WMI/CIM via PowerShell (sandbox or permission restriction).")

        p_res = run_cmd(["powercfg", "/getactivescheme"])
        if p_res["ok"]:
            info["power_plan"] = p_res["stdout"]

    elif sys_name == "Linux":
        # CPU & Memory from /proc
        try:
            cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
            models = re.findall(r"model name\s*:\s*(.+)", cpuinfo)
            info["cpu"] = {"model": models[0] if models else platform.processor(), "logical_cores": os.cpu_count()}
        except Exception as exc:
            info["errors"].append(f"/proc/cpuinfo error: {exc}")

        try:
            meminfo = Path("/proc/meminfo").read_text(encoding="utf-8", errors="replace")
            mem_kv = dict(re.findall(r"^(\w+):\s+(\d+)", meminfo, re.M))
            info["memory"] = {
                "physical_total_gb": round(int(mem_kv.get("MemTotal", 0)) / (1024 * 1024), 2),
                "physical_available_gb": round(int(mem_kv.get("MemAvailable", 0)) / (1024 * 1024), 2),
                "swap_total_gb": round(int(mem_kv.get("SwapTotal", 0)) / (1024 * 1024), 2),
                "swap_free_gb": round(int(mem_kv.get("SwapFree", 0)) / (1024 * 1024), 2),
            }
        except Exception as exc:
            info["errors"].append(f"/proc/meminfo error: {exc}")

        lspci = run_cmd(["lspci"])
        if lspci["ok"]:
            info["gpus"] = [
                line for line in lspci["stdout"].splitlines()
                if any(k in line for k in ("VGA", "3D controller", "Display controller"))
            ]

    elif sys_name == "Darwin":
        cpu_brand = run_cmd(["sysctl", "-n", "machdep.cpu.brand_string"])
        mem_bytes = run_cmd(["sysctl", "-n", "hw.memsize"])
        info["cpu"] = {"model": cpu_brand["stdout"] if cpu_brand["ok"] else platform.processor(), "logical_cores": os.cpu_count()}
        if mem_bytes["ok"] and mem_bytes["stdout"].isdigit():
            info["memory"] = {"physical_total_gb": round(int(mem_bytes["stdout"]) / (1024 ** 3), 2)}

    return info


def discover_storage() -> Dict[str, Any]:
    """Discover physical disks, volumes/mounts, storage pools (DrivePool/ZFS/MergerFS), and profile junctions."""
    sys_name = platform.system()
    storage: Dict[str, Any] = {
        "physical_disks": [],
        "volumes": [],
        "pools_detected": [],
        "profile_junctions": [],
        "errors": [],
    }

    if sys_name == "Windows":
        ps_drives = r"""
        Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -ne $null -or $_.Free -ne $null } | ForEach-Object {
            [PSCustomObject]@{
                Name = $_.Name
                Root = $_.Root
                FreeGB = [math]::Round($_.Free / 1GB, 2)
                UsedGB = [math]::Round($_.Used / 1GB, 2)
                TotalGB = [math]::Round(($_.Free + $_.Used) / 1GB, 2)
            }
        }
        """
        vols = run_powershell_json(ps_drives)
        if isinstance(vols, dict):
            vols = [vols]
        storage["volumes"] = vols or []

        ps_phys = r"""
        $disks = Get-PhysicalDisk | Select-Object FriendlyName, SerialNumber, MediaType, BusType, HealthStatus, @{N='SizeGB';E={[math]::Round($_.Size/1GB,2)}}
        $vols = Get-Volume | Where-Object { $_.DriveLetter } | Select-Object DriveLetter, FileSystemLabel, FileSystem, HealthStatus, @{N='SizeGB';E={[math]::Round($_.Size/1GB,2)}}, @{N='FreeGB';E={[math]::Round($_.SizeRemaining/1GB,2)}}
        [PSCustomObject]@{ PhysicalDisks=$disks; VolumesDetail=$vols }
        """
        phys_data = run_powershell_json(ps_phys)
        if isinstance(phys_data, dict):
            pd = phys_data.get("PhysicalDisks")
            if isinstance(pd, dict):
                pd = [pd]
            storage["physical_disks"] = pd or []
            vd = phys_data.get("VolumesDetail")
            if isinstance(vd, dict):
                vd = [vd]
            if vd:
                storage["volumes_detail"] = vd
                for v in vd:
                    fs = str(v.get("FileSystem") or "")
                    label = str(v.get("FileSystemLabel") or "")
                    if "CoveFS" in fs or "DrivePool" in label:
                        storage["pools_detected"].append({
                            "type": "StableBit DrivePool (CoveFS)",
                            "drive_letter": v.get("DriveLetter"),
                            "label": label,
                            "size_gb": v.get("SizeGB"),
                            "free_gb": v.get("FreeGB"),
                        })

        # Check for PoolPart.* folders on drive roots (even when Get-Volume is restricted by sandbox)
        for v in storage["volumes"]:
            root = v.get("Root")
            if root and os.path.isdir(root):
                try:
                    for entry in os.listdir(root):
                        if entry.startswith("PoolPart."):
                            storage["pools_detected"].append({
                                "type": "StableBit DrivePool Member Disk",
                                "drive": root,
                                "poolpart_folder": entry,
                            })
                except Exception:
                    pass

        # Check AppData junctions in user profile
        ps_junc = r"""
        $paths = @("$env:USERPROFILE\AppData\Roaming", "$env:USERPROFILE\AppData\Local")
        Get-ChildItem -Path $paths -Force -ErrorAction SilentlyContinue | Where-Object { $_.Attributes -match 'ReparsePoint' } | Select-Object FullName, Target, LinkType
        """
        juncs = run_powershell_json(ps_junc)
        if isinstance(juncs, dict):
            juncs = [juncs]
        storage["profile_junctions"] = juncs or []

        # Check mounted SMB / network NAS shares (critical when running from a laptop)
        ps_smb = r"""
        Get-SmbMapping | Select-Object LocalPath, RemotePath, Status
        """
        smb = run_powershell_json(ps_smb)
        if isinstance(smb, dict):
            smb = [smb]
        storage["mounted_network_shares"] = smb or []

    else:
        # Linux / macOS
        lsblk = run_cmd(["lsblk", "-J", "-o", "NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,MODEL,TRAN"])
        if lsblk["ok"] and lsblk["stdout"]:
            try:
                storage["physical_disks"] = json.loads(lsblk["stdout"]).get("blockdevices", [])
            except json.JSONDecodeError:
                pass

        df = run_cmd(["df", "-hT"] if sys_name == "Linux" else ["df", "-h"])
        if df["ok"]:
            storage["volumes"] = df["stdout"].splitlines()
            for line in df["stdout"].splitlines():
                if any(p in line for p in ("fuse.mergerfs", "zfs", "btrfs", "md")):
                    storage["pools_detected"].append(line)

        # Detect mounted SMB / NFS / AFP network shares on Linux or macOS laptops
        mount_res = run_cmd(["mount"])
        if mount_res["ok"]:
            storage["mounted_network_shares"] = [
                line for line in mount_res["stdout"].splitlines()
                if any(fs in line.lower() for fs in ("cifs", "smb", "smbfs", "nfs", "afp", "//"))
            ]

        zpool = run_cmd(["zpool", "list"])
        if zpool["ok"] and zpool["stdout"]:
            storage["pools_detected"].append({"type": "ZFS", "output": zpool["stdout"]})

    return storage


def discover_services() -> Dict[str, Any]:
    """Discover Docker containers, Compose stacks, and native homelab/media/backup services."""
    sys_name = platform.system()
    services: Dict[str, Any] = {
        "docker_installed": shutil.which("docker") is not None,
        "docker_containers": [],
        "docker_compose_projects": [],
        "homelab_processes": [],
        "homelab_services": [],
        "errors": [],
    }

    if services["docker_installed"]:
        dps = run_cmd(["docker", "ps", "-a", "--format", "{{json .}}"])
        if dps["ok"] and dps["stdout"]:
            for line in dps["stdout"].splitlines():
                try:
                    services["docker_containers"].append(json.loads(line))
                except json.JSONDecodeError:
                    pass

        dcls = run_cmd(["docker", "compose", "ls", "--format", "json"])
        if dcls["ok"] and dcls["stdout"]:
            try:
                services["docker_compose_projects"] = json.loads(dcls["stdout"])
            except json.JSONDecodeError:
                pass

    target_keywords = (
        "jellyfin", "plex", "emby", "radarr", "sonarr", "lidarr", "prowlarr",
        "bazarr", "readarr", "whisparr", "cleanuparr", "biglybt", "qbittorrent",
        "transmission", "deluge", "sabnzbd", "nzbget", "kopia", "spx",
        "shadowprotect", "imagemanager", "restic", "borg", "syncthing",
        "tailscale", "wireguard", "openvpn", "caddy", "nginx", "traefik",
        "seerr", "overseerr", "jellyseerr", "calibre", "flaresolverr",
    )

    if sys_name == "Windows":
        ps_proc = r"""
        Get-Process | Select-Object Id, ProcessName, @{N='WorkingSetMB';E={[math]::Round($_.WorkingSet64/1MB,1)}}
        """
        procs = run_powershell_json(ps_proc)
        if isinstance(procs, dict):
            procs = [procs]
        for p in (procs or []):
            pname = str(p.get("ProcessName") or "").lower()
            if any(k in pname for k in target_keywords):
                services["homelab_processes"].append(p)

        ps_svc = r"""
        Get-Service | Select-Object Name, DisplayName, Status, StartType
        """
        svcs = run_powershell_json(ps_svc)
        if isinstance(svcs, dict):
            svcs = [svcs]
        for s in (svcs or []):
            sname = (str(s.get("Name") or "") + " " + str(s.get("DisplayName") or "")).lower()
            if any(k in sname for k in target_keywords):
                services["homelab_services"].append(s)
    else:
        ps_out = run_cmd(["ps", "-eo", "pid,comm,args"])
        if ps_out["ok"]:
            for line in ps_out["stdout"].splitlines():
                low = line.lower()
                if any(k in low for k in target_keywords):
                    services["homelab_processes"].append(line.strip())

    return services


def parse_ssh_config() -> List[Dict[str, str]]:
    """Parse ~/.ssh/config for known homelab/router host aliases (read-only, no keys read)."""
    ssh_cfg = Path.home() / ".ssh" / "config"
    hosts: List[Dict[str, str]] = []
    if not ssh_cfg.is_file():
        return hosts
    try:
        current: Optional[Dict[str, str]] = None
        for raw_line in ssh_cfg.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                continue
            key, val = parts[0].lower(), parts[1].strip()
            if key == "host":
                if current and current.get("alias") != "*":
                    hosts.append(current)
                current = {"alias": val}
            elif current is not None and key in ("hostname", "port", "user"):
                current[key] = val
        if current and current.get("alias") != "*":
            hosts.append(current)
    except Exception:
        pass
    return hosts


def ping_single_ip(ip_str: str) -> Optional[str]:
    """Send a single fast ping (timeout 500ms) to populate ARP/neighbor cache and detect live hosts."""
    sys_name = platform.system()
    if sys_name == "Windows":
        cmd = ["ping", "-n", "1", "-w", "400", ip_str]
    elif sys_name == "Darwin":
        cmd = ["ping", "-c", "1", "-W", "400", ip_str]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", ip_str]
    res = run_cmd(cmd, timeout=3)
    if res["ok"] and ("ttl=" in res["stdout"].lower() or "bytes from" in res["stdout"].lower()):
        return ip_str
    return None


def discover_network(max_hosts: int, subnet_override: Optional[str] = None) -> Dict[str, Any]:
    """Discover local NIC IPs (including Dual-IP setups), SSH config targets, and LAN neighbors."""
    sys_name = platform.system()
    net: Dict[str, Any] = {
        "local_interfaces": [],
        "dual_ip_interfaces_detected": [],
        "ssh_config_hosts": parse_ssh_config(),
        "discovery_method": None,
        "lan_neighbors": [],
        "errors": [],
    }

    detected_primary_subnet: Optional[str] = subnet_override

    if sys_name == "Windows":
        ps_ip = r"""
        Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -ne '127.0.0.1' -and $_.IPAddress -notlike '169.254.*' } | Select-Object InterfaceAlias, IPAddress, PrefixLength
        """
        ips = run_powershell_json(ps_ip)
        if isinstance(ips, dict):
            ips = [ips]
        net["local_interfaces"] = ips or []

        by_iface: Dict[str, List[str]] = {}
        for item in net["local_interfaces"]:
            alias = str(item.get("InterfaceAlias") or "")
            ip_val = str(item.get("IPAddress") or "")
            plen = item.get("PrefixLength") or 24
            if alias and ip_val:
                by_iface.setdefault(alias, []).append(ip_val)
                if not detected_primary_subnet and ip_val.startswith(("192.168.", "10.", "172.")):
                    try:
                        net_obj = ipaddress.ip_network(f"{ip_val}/{plen}", strict=False)
                        detected_primary_subnet = str(net_obj)
                    except ValueError:
                        pass

        for alias, ip_list in by_iface.items():
            if len(ip_list) > 1:
                net["dual_ip_interfaces_detected"].append({
                    "interface": alias,
                    "ip_addresses": ip_list,
                    "note": "Multiple IPv4 addresses on single NIC (potential Dual-IP VPN split-tunnel topology)",
                })
    else:
        ip_cmd = run_cmd(["ip", "-j", "-4", "addr", "show"]) if shutil.which("ip") else run_cmd(["ifconfig"])
        if ip_cmd["ok"]:
            net["local_interfaces"] = ip_cmd["stdout"]
            m = re.search(r"((?:192\.168|10|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+)/(\d+)", ip_cmd["stdout"])
            if m and not detected_primary_subnet:
                try:
                    detected_primary_subnet = str(ipaddress.ip_network(f"{m.group(1)}/{m.group(2)}", strict=False))
                except ValueError:
                    pass

    # LAN Neighbor Discovery: Try nmap first if available, else fallback to native ARP + bounded ping sweep
    nmap_bin = shutil.which("nmap")
    if nmap_bin and detected_primary_subnet:
        net["discovery_method"] = f"nmap -sn ({detected_primary_subnet})"
        nmap_res = run_cmd([nmap_bin, "-sn", detected_primary_subnet], timeout=30)
        if nmap_res["ok"]:
            for line in nmap_res["stdout"].splitlines():
                if line.startswith("Nmap scan report for") or "MAC Address:" in line:
                    net["lan_neighbors"].append(line.strip())
    else:
        net["discovery_method"] = "native_arp_and_ping_fallback"
        # Optional bounded ping sweep to warm the ARP cache
        if detected_primary_subnet and max_hosts > 0:
            try:
                net_obj = ipaddress.ip_network(detected_primary_subnet, strict=False)
                all_hosts = [str(ip) for ip in net_obj.hosts()]
                # Always include common router/server low (.1-.40) and mid (.90-.130) IPs up to max_hosts
                priority_ips = [ip for ip in all_hosts if int(ip.split(".")[-1]) in list(range(1, 45)) + list(range(95, 135))]
                target_ips = (priority_ips + [ip for ip in all_hosts if ip not in priority_ips])[:max_hosts]
                with concurrent.futures.ThreadPoolExecutor(max_workers=24) as pool:
                    list(pool.map(ping_single_ip, target_ips))
            except Exception as exc:
                net["errors"].append(f"Ping sweep error: {exc}")

        # Read ARP / Neighbor table
        arp_res = run_cmd(["arp", "-a"])
        if arp_res["ok"]:
            for line in arp_res["stdout"].splitlines():
                low = line.lower()
                if any(t in low for t in ("dynamic", "dynamique", "static", "statique", "ether", "lladdr")):
                    if not any(mcast in low for mcast in ("224.0.", "239.", "255.255.255.255", "ff-ff-ff-ff-ff-ff")):
                        net["lan_neighbors"].append(line.strip())

    return net


# Known homelab, NAS, virtualization, media, and download service ports for agentless probing
HOMELAB_PORT_MAP: Dict[int, str] = {
    22: "SSH",
    80: "HTTP / Web UI / Reverse Proxy",
    443: "HTTPS / Web UI / Reverse Proxy",
    445: "SMB / CIFS NAS Share",
    2049: "NFS NAS Share",
    2283: "Immich Photo Server",
    3000: "Grafana / Gitea / AdGuard Home",
    32400: "Plex Media Server",
    5000: "Synology DSM (HTTP) / UPnP",
    5001: "Synology DSM (HTTPS)",
    5055: "Seerr / Overseerr / Jellyseerr",
    6767: "Bazarr (Subtitles)",
    7878: "Radarr (Movies)",
    8006: "Proxmox VE Web UI",
    8080: "QNAP QTS / qBittorrent / SABnzbd / Web UI",
    8083: "Calibre-Web / Calibre-Web-Automated",
    8084: "Shelfmark / CWA Book Downloader",
    8085: "qBittorrent / Custom Web UI",
    8096: "Jellyfin / Emby Media Server (HTTP)",
    8123: "Home Assistant",
    8191: "FlareSolverr",
    8192: "FlareSolverr (Mapped)",
    8384: "Syncthing",
    8686: "Lidarr (Music)",
    8989: "Sonarr (TV / Anime)",
    9000: "Portainer (HTTP) / MinIO",
    9090: "Cockpit / Prometheus / Sabnzbd",
    9091: "Transmission / BiglyBT RPC Web UI",
    9443: "Portainer (HTTPS)",
    9696: "Prowlarr (Indexers)",
    11011: "Cleanuparr",
    37996: "Custom Router SSH (Asuswrt-Merlin)",
}


def probe_host_port(host: str, port: int, timeout: float = 0.45) -> Optional[Dict[str, Any]]:
    """Fast TCP connect check against a single (host, port) pair."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"port": port, "service_hint": HOMELAB_PORT_MAP.get(port, "Unknown Service")}
    except Exception:
        return None


def probe_remote_host_ports(host: str, ports: Optional[List[int]] = None) -> List[Dict[str, Any]]:
    """Concurrently probe a remote NAS/server IP or hostname for open homelab service ports."""
    target_ports = ports or sorted(HOMELAB_PORT_MAP.keys())
    open_services: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as pool:
        futures = {pool.submit(probe_host_port, host, p): p for p in target_ports}
        for fut in concurrent.futures.as_completed(futures):
            res = fut.result()
            if res is not None:
                open_services.append(res)
    return sorted(open_services, key=lambda x: x["port"])


def inspect_remote_ssh_node(ssh_target: str) -> Dict[str, Any]:
    """
    Execute a 100% read-only POSIX one-liner over non-interactive SSH (`BatchMode=yes`)
    against a remote NAS (Synology/TrueNAS/Unraid), Proxmox node, Linux server, or router.
    Requires no Python installation on the remote device.
    """
    remote_cmd = (
        "echo '===UNAME==='; uname -a 2>/dev/null; "
        "echo '===UPTIME==='; uptime 2>/dev/null; "
        "echo '===OS_RELEASE==='; cat /etc/os-release 2>/dev/null | head -n 8; "
        "echo '===DF==='; df -hT 2>/dev/null || df -h 2>/dev/null; "
        "echo '===POOLS==='; zpool list 2>/dev/null; cat /proc/mdstat 2>/dev/null; "
        "echo '===DOCKER==='; docker ps --format '{{.Names}}|{{.Image}}|{{.Status}}|{{.Ports}}' 2>/dev/null"
    )
    res = run_cmd(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=accept-new", ssh_target, remote_cmd],
        timeout=20,
    )
    if not res["ok"] and not res["stdout"]:
        return {
            "ssh_target": ssh_target,
            "reachable_via_ssh": False,
            "error": res["stderr"] or "SSH connection failed or requires interactive password/key approval.",
        }

    sections: Dict[str, List[str]] = {}
    current_sec = "GENERAL"
    for line in res["stdout"].splitlines():
        if line.startswith("===") and line.endswith("==="):
            current_sec = line.strip("=")
            sections[current_sec] = []
        else:
            sections.setdefault(current_sec, []).append(line)

    containers = []
    for cline in sections.get("DOCKER", []):
        parts = cline.split("|")
        if len(parts) >= 3:
            containers.append({
                "name": parts[0],
                "image": parts[1],
                "status": parts[2],
                "ports": parts[3] if len(parts) > 3 else "",
            })

    return {
        "ssh_target": ssh_target,
        "reachable_via_ssh": True,
        "uname": " ".join(sections.get("UNAME", [])).strip(),
        "uptime": " ".join(sections.get("UPTIME", [])).strip(),
        "os_release": sections.get("OS_RELEASE", []),
        "filesystems_df": sections.get("DF", []),
        "raid_or_zfs_pools": [l for l in sections.get("POOLS", []) if l.strip()],
        "docker_containers": containers,
    }


def extract_candidate_ips_from_neighbors(neighbors: List[str], max_scan_hosts: int = 16) -> List[str]:
    """Extract unique unicast IPv4 addresses from ARP/nmap neighbor lines."""
    seen: List[str] = []
    for line in neighbors:
        for m in re.findall(r"\b((?:192\.168|10|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+)\b", line):
            if not m.endswith(".255") and m not in seen:
                seen.append(m)
                if len(seen) >= max_scan_hosts:
                    return seen
    return seen


def discover_remote(
    target_hosts: Optional[List[str]] = None,
    ssh_targets: Optional[List[str]] = None,
    auto_scan_lan_neighbors: bool = True,
    max_lan_hosts: int = 16,
) -> Dict[str, Any]:
    """
    Discover remote NAS/server nodes and services from a client laptop or workstation.
    1. Probes target IPs (or auto-discovered LAN neighbors / mounted NAS share hosts / SSH config hosts)
       for common homelab & NAS web UI / SMB / NFS / *Arr / Plex / Jellyfin / Docker ports.
    2. Optionally performs agentless read-only SSH inventory on specified `--ssh-target` hosts.
    """
    remote_report: Dict[str, Any] = {
        "probed_hosts": [],
        "ssh_inventories": [],
        "errors": [],
    }

    candidates: List[str] = []
    for h in (target_hosts or []):
        for item in h.split(","):
            clean = item.strip()
            if clean and clean not in candidates:
                candidates.append(clean)

    # Also pull hostnames/IPs from ~/.ssh/config
    for sc in parse_ssh_config():
        hname = sc.get("hostname") or sc.get("alias")
        if hname and hname not in candidates and not any(c in hname for c in ("*", "github.com", "gitlab.com")):
            candidates.append(hname)

    # If auto_scan_lan_neighbors is enabled and few explicit targets were given, pull from ARP table
    if auto_scan_lan_neighbors and len(candidates) < max_lan_hosts:
        arp_res = run_cmd(["arp", "-a"])
        if arp_res["ok"]:
            for ip_addr in extract_candidate_ips_from_neighbors(arp_res["stdout"].splitlines(), max_scan_hosts=max_lan_hosts):
                if ip_addr not in candidates:
                    candidates.append(ip_addr)

    for host in candidates[:max_lan_hosts]:
        open_ports = probe_remote_host_ports(host)
        if open_ports:
            remote_report["probed_hosts"].append({
                "host": host,
                "open_homelab_ports": open_ports,
            })

    # Optional read-only SSH inspection
    ssh_list: List[str] = []
    for st in (ssh_targets or []):
        for item in st.split(","):
            clean = item.strip()
            if clean and clean not in ssh_list:
                ssh_list.append(clean)

    for st in ssh_list:
        remote_report["ssh_inventories"].append(inspect_remote_ssh_node(st))

    return remote_report


def write_output(data: Dict[str, Any], output_path: str) -> None:
    """Write formatted JSON report to disk and print a concise status message to stdout."""
    out_file = Path(output_path).expanduser().resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with out_file.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    print(f"Success! Discovery report written to: {out_file}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="discover_homelab.py",
        description="Read-only cross-platform Homelab Discovery CLI for the homelab-architect skill.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_host = sub.add_parser("host", help="Discover host CPU, GPU, RAM, commit/pagefile, power plan, and .wslconfig")
    p_host.add_argument("--output", required=True, help="Output JSON file path")

    p_storage = sub.add_parser("storage", help="Discover physical disks, volumes, pools (DrivePool/ZFS/MergerFS), and junctions")
    p_storage.add_argument("--output", required=True, help="Output JSON file path")

    p_services = sub.add_parser("services", help="Discover Docker containers, Compose projects, and homelab services/processes")
    p_services.add_argument("--output", required=True, help="Output JSON file path")

    p_net = sub.add_parser("network", help="Discover local NIC IPs, SSH config hosts, and LAN neighbors (nmap or ARP fallback)")
    p_net.add_argument("--max-hosts", type=int, required=True, help="Maximum LAN host IPs to probe during ping/ARP fallback (e.g. 64)")
    p_net.add_argument("--subnet", default=None, help="Optional IPv4 CIDR subnet override (e.g. 192.168.1.0/24)")
    p_net.add_argument("--output", required=True, help="Output JSON file path")

    p_rem = sub.add_parser("remote", help="Discover services & storage on remote NAS/servers from a laptop (TCP port probe + optional read-only SSH)")
    p_rem.add_argument("--hosts", nargs="*", default=[], help="Optional comma- or space-separated remote NAS/server IPs or hostnames to probe")
    p_rem.add_argument("--ssh-targets", nargs="*", default=[], help="Optional SSH targets (e.g. root@nas, alias from ~/.ssh/config) for read-only SSH inventory")
    p_rem.add_argument("--max-hosts", type=int, required=True, help="Maximum LAN neighbors to port-probe for NAS/homelab services (e.g. 16)")
    p_rem.add_argument("--output", required=True, help="Output JSON file path")

    p_full = sub.add_parser("full", help="Run host, storage, services, network, and remote NAS discovery in one pass")
    p_full.add_argument("--max-hosts", type=int, required=True, help="Maximum LAN host IPs to probe during ping/ARP fallback (e.g. 64)")
    p_full.add_argument("--subnet", default=None, help="Optional IPv4 CIDR subnet override (e.g. 192.168.1.0/24)")
    p_full.add_argument("--remote-hosts", nargs="*", default=[], help="Optional remote NAS/server IPs or hostnames to port-probe")
    p_full.add_argument("--ssh-targets", nargs="*", default=[], help="Optional remote SSH targets for read-only SSH inventory")
    p_full.add_argument("--output", required=True, help="Output JSON file path")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    now_iso = datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat()

    try:
        if args.subcommand == "host":
            payload = {"timestamp": now_iso, "module": "host", "host": discover_host()}
        elif args.subcommand == "storage":
            payload = {"timestamp": now_iso, "module": "storage", "storage": discover_storage()}
        elif args.subcommand == "services":
            payload = {"timestamp": now_iso, "module": "services", "services": discover_services()}
        elif args.subcommand == "network":
            payload = {
                "timestamp": now_iso,
                "module": "network",
                "network": discover_network(max_hosts=args.max_hosts, subnet_override=args.subnet),
            }
        elif args.subcommand == "remote":
            payload = {
                "timestamp": now_iso,
                "module": "remote",
                "remote": discover_remote(
                    target_hosts=args.hosts,
                    ssh_targets=args.ssh_targets,
                    auto_scan_lan_neighbors=True,
                    max_lan_hosts=args.max_hosts,
                ),
            }
        elif args.subcommand == "full":
            net_data = discover_network(max_hosts=args.max_hosts, subnet_override=args.subnet)
            payload = {
                "timestamp": now_iso,
                "module": "full",
                "host": discover_host(),
                "storage": discover_storage(),
                "services": discover_services(),
                "network": net_data,
                "remote": discover_remote(
                    target_hosts=args.remote_hosts,
                    ssh_targets=args.ssh_targets,
                    auto_scan_lan_neighbors=True,
                    max_lan_hosts=min(args.max_hosts, 16),
                ),
            }
        else:
            parser.print_help()
            return 1

        write_output(payload, args.output)
        return 0
    except Exception as exc:
        print(f"Error executing discovery subcommand '{args.subcommand}': {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
