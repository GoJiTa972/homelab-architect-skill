# MASTER STATE DOCUMENT: HOMELAB ARCHITECTURE (v1.0.0)

**Last Updated: YYYY-MM-DD**

**Status:** Initialized / Baseline

## 1. Hardware & Compute

- **Host Server Name & OS:** `<HOSTNAME>` (`<OS_VERSION>`)
- **CPU:** `<CPU_MODEL>`
- **GPU:** `<GPU_MODEL_AND_HW_TRANSCODING_ROLE>`
- **Motherboard / Platform:** `<MOTHERBOARD_OR_SYSTEM_MODEL>`
- **RAM & Virtual Memory / Commit Bounds:** `<PHYSICAL_RAM_GB>` physical RAM | `<PAGEFILE_OR_SWAP_CONFIG>` | `<WSL2_OR_VM_MEMORY_CAPS>`
- **Direct Attached / Network Storage Hardware (DAS / NAS):** `<DAS_OR_NAS_MODEL_AND_INTERCONNECT>`
- **Primary Client & Streaming Endpoints:** `<SHIELD_APPLETV_HTPC_TV_ENDPOINTS>`
- **Host Display & Remote Desktop Topology:** `<MONITOR_LAYOUT_AND_RDP_CONFIG>`

## 2. Storage & Backup Architecture

### Physical Disk & Pool Topology

- **High-I/O NVMe / SSD Staging Tier(s):** `<DRIVE_OR_MOUNT>` (`<PURPOSE: TORRENT_STAGING / CACHE / INGEST>`)
- **Pool / Array Member Disks:**
  - `<DISK_1_MOUNT_OR_ID>`: `<SIZE_AND_MODEL>` (`<POOL_ROLE>`)
  - `<DISK_2_MOUNT_OR_ID>`: `<SIZE_AND_MODEL>` (`<POOL_ROLE>`)

### Logical Volumes & Isolation Rules

- **Primary Media / Data Pool:** `<POOL_MOUNT_E.G._V:\_OR_/mnt/pool>` orchestrated by `<DRIVEPOOL_MERGERFS_ZFS_UNRAID>`.
- **Application / Database / VHDX Storage:** `<FAST_INTERNAL_SSD_MOUNT>` *(Constraint: Keep live WSL2 VHDX / SQLite databases on internal non-USB storage to prevent bus-reset corruption)*.

### Disaster Recovery Pipelines & Backup I/O Schedule

- **Primary Local Backup Target:** `<BACKUP_DRIVE_OR_NAS>` (`<SHADOWPROTECT_KOPIA_RESTIC_BORG_VEEAM>`)
- **Offsite / Cloud Backup Target:** `<OFFSITE_TARGET_AND_ENCRYPTION>`
- **Staggered Backup & Maintenance I/O Schedule:**
  - `<HH:MM>`: `<JOB_1_NAME_AND_TARGET>`
  - `<HH:MM>`: `<JOB_2_NAME_AND_TARGET>`
- **Failure Alerting:** `<SMTP_OR_WEBHOOK_NOTIFICATION_CONFIG>`

## 3. Network & VPN Routing

- **ISP & WAN Uplink:** `<ISP_SPEED_AND_CONNECTION_TYPE>`
- **Router & Mesh / AP Topology:** `<MAIN_ROUTER_MODEL_IP_FIRMWARE>` + `<MESH_NODES_OR_APS_AND_BACKHAUL>`
- **Wireless Stability Baseline:** `<2.4GHZ_AND_5GHZ_CHANNELS_WIDTH_ROAMING_THRESHOLDS>`
- **QoS / Traffic Shaping:** `<QOS_ENGINE_AND_BANDWIDTH_LIMITS>`
- **VPN & Split-Tunneling Architecture:** `<VPN_PROVIDER_WIREGUARD_OPENVPN_AND_SPLIT_TUNNEL_IPS_OR_VLANS>`
- **Port Forwarding Automation:** `<NAT_PMP_UPNP_OR_CUSTOM_SCRIPTS>`

## 4. Media Acquisition (Downloads, Indexers & Automation Stack)

- **Download Client(s):** `<BIGLYBT_QBITTORRENT_SABNZBD_NZBGET>` (Bound to: `<VPN_IP_OR_INTERFACE>`, Staging Path: `<HIGH_IO_STAGING_PATH>`)
- **Indexer Manager:** `<PROWLARR_JACKETT>` (`<PORT_AND_PROXY_CONFIG>`)
- **Automation Stack (`*Arr` / Media Managers):**
  - **Movies (`Radarr`):** `<PORT_ROOT_FOLDER_AND_PROFILE>`
  - **TV / Anime (`Sonarr`):** `<PORT_ROOT_FOLDER_AND_PROFILE>`
  - **Music (`Lidarr`):** `<PORT_ROOT_FOLDER_AND_PROFILE>`
  - **Books (`Shelfmark` / `Readarr` / `CWA`):** `<PORT_AND_INGEST_FLOW>`
  - **Subtitles (`Bazarr`):** `<PORT_AND_PROVIDERS>`
  - **Queue Hygiene (`Cleanuparr` / `Decluttarr`):** `<PORT_AND_BLOCKLIST_RULES>`

## 5. Media Serving & Client Ecosystem

- **Media Server Backend:** `<JELLYFIN_PLEX_EMBY>` (`<DEPLOYMENT_TYPE_SERVICE_OR_CONTAINER>`, Port: `<PORT>`)
  - **Execution Context & Permissions:** `<SERVICE_ACCOUNT_OR_PUID_PGID>`
  - **Data / Metadata / Cache Paths:** `<CONFIG_AND_SSD_CACHE_PATHS>`
  - **Library Root Paths:** `<MEDIA_LIBRARY_PATHS>`
  - **Hardware Acceleration / Trickplay:** `<GPU_API_AND_SCHEDULE>`
- **Living Room / Home Theater Ecosystem:** `<TV_MODEL_AVR_MODEL_EARC_PASSTHROUGH_SETTINGS>`
- **Secondary / Desktop / Mobile Clients:** `<MOONFIN_KODI_EBOOK_READERS_SMART_HOME_BINDINGS>`

## 6. Storage & Filesystem Protocol

- **Hardlink & Ingest Routing Rules:** `<ATOMIC_HARDLINK_OR_SSD_TO_POOL_MOVE_ARCHITECTURE>`
- **Filesystem Watcher & Scanner Rules:** `<INOTIFY_READDIRECTORYCHANGESW_WEBHOOKS_AND_IGNORE_FILES>`

## 7. Containerization & Application Sandboxing

- **Container Engine & Runtime:** `<DOCKER_DESKTOP_WSL2_OR_LINUX_DOCKER_ENGINE_OR_PROXMOX>`
- **Volume & Bind-Mount Constraints:** `<NATIVE_EXT4_VOLUMES_VS_BIND_MOUNTS_AND_UID_OWNERSHIP>`
- **Compose Blueprint Locations:**
  - `<STACK_1_NAME>`: `<ABSOLUTE_PATH_TO_DOCKER_COMPOSE_YAML>`

### Container Update & Rollback Procedure

```bash
cd "<COMPOSE_PROJECT_DIRECTORY>"
docker compose pull
docker compose up -d
```
- **Rollback:** Pin the previous working image tag in `docker-compose.yaml` and re-run `docker compose up -d`.

## 8. Document History (Incremental Deltas)

### Initial Baseline: v1.0.0
- Initialized Master State Document via `homelab-architect` onboarding and discovery.

## 9. Foundational Evolution Ledger (How We Got Here)

- **Key Architectural Decisions & Lessons Learned:** Document major migrations, retired hardware/RAID controllers, virtual filesystem gotchas, and why current isolation rules exist so future troubleshooting never repeats past pitfalls.

## 10. Enforcement Warning on Architectural Conjecture

**CRITICAL PROTOCOL REQUIREMENT:** Under no circumstances shall configuration parameters, absolute directory trees, or operational limits be assumed based on generic software documentation templates. Every layer of this homelab stack exhibits specific, interdependent operational traits. Independent read-only verification of paths, permissions, and cross-layer dependencies is required before committing changes to the active environment.
