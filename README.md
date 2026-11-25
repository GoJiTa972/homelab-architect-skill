# Homelab Architect & Ops Engine Skill (`homelab-architect`)

An open-source, cross-agent **Homelab Architect & Ops Engine** skill for **Google Antigravity**, **Claude Code**, **Gemini CLI**, **Codex**, **OpenCode**, and **Cursor** â€” with an optional **Cloud Companion Bridge** for **Google Gemini Web Gems**, **Claude Projects**, and **ChatGPT Projects**.

Built from real-world homelab operations, `homelab-architect` turns your AI coding agent into a stateful, zero-fluff **Senior Systems Architect & Disaster Recovery Lead** that remembers your exact hardware topology, storage pools, router/VPN split-tunneling, media/container stacks, and backup I/O schedules across sessions.

---

## Key Features

- **Phase 0 Onboarding & Auto-Discovery Wizard (Local Server OR Laptop-to-NAS)**:
  - Works whether your agent runs **directly on your homelab server** (`local_host`), **on a laptop managing a remote NAS/Proxmox/Linux box over the LAN** (`remote_nas_or_servers`), or a **hybrid of both** (`hybrid`).
  - Includes a **100% read-only, pure-stdlib Python 3 discovery CLI** ([`scripts/discover_homelab.py`](scripts/discover_homelab.py)) that runs on **Windows, Linux, and macOS** with **zero external `pip` dependencies**.
  - **Local Discovery**: Inventories CPU/GPU/RAM/commit bounds, physical disks & storage pools (**StableBit DrivePool CoveFS, ZFS, MergerFS, Btrfs, mdadm**), mounted **SMB/NFS NAS shares**, running **Docker Compose** stacks, and native media/backup services (`Jellyfin`, `Plex`, `*Arr`, `BiglyBT`, `qBittorrent`, `Kopia`, `ShadowProtect`, `Restic`, `Borg`).
  - **Remote NAS / Server Discovery (`remote` subcommand)**: Probes LAN neighbors or specified NAS IPs across 30+ homelab TCP ports (`Synology DSM`, `Proxmox`, `QNAP`, `Plex`, `Jellyfin`, `*Arr`, `Seerr`, `Portainer`, `Home Assistant`, `Immich`, `SMB/NFS`) without needing `nmap` or SSHâ€”and if you have SSH access (`--ssh-targets user@nas`), pulls a 100% read-only remote inventory (`uname`, `df -hT`, `zpool`/`mdstat`, `docker ps`) with zero software installed on the NAS!
- **Pluggable "Source of Truth" Document Backend**:
  - **Local Markdown Mode (`local_markdown`)**: Stores `MASTER_STATE.md`, `HOMELAB_AGENT_SYNC.md`, and `SOP.md` locally (ideal for Claude Code, Obsidian vaults, Git repos, or Nextcloud/Syncthing/Drive desktop folders).
  - **Google Docs Cloud Mode (`google_docs`)**: Uses the `gdocs` / `gdrive` skills so a local CLI agent and a cloud **Gemini Web Gem** read and write to the exact same live Google Docs in real time.
  - **Custom Wiki / MCP Mode (`custom_mcp`)**: Connects to Notion, Outline, BookStack, or any MCP document server.
- **Battle-Tested Operational Guardrails (SOP V5)**:
  - **Hub & Spoke Model**: Seamlessly switches between deep technical execution (*Spoke*) and high-level architectural documentation custody (*Hub*).
  - **Verify, Never Guess ("No Default Paths" & Read-Before-Write Protocol)**: Always verifies live state read-only and backs up configs before mutating.
  - **Mandatory One-Line Rollback**: Every mutating command, registry edit, router script, or container update includes an explicit one-line rollback command.
  - **Cross-Layer Impact Assessment & `[CAVEAT WARNING]`**: Catches virtual filesystem hardlink/watcher blind spots, USB bus reset risks on virtual disks (`.vhdx`), and backup I/O collisions before they cause a 2 AM disaster.
  - **Data-Loss Panic Mode**: Immediately halts writes on degraded disks/pools and pivots to verified backup mounts instead of destructive repair commands.

---

## Repository Structure

```text
homelab-architect-skill/
â”œâ”€â”€ SKILL.md                           # Main agent skill definition (Antigravity, Claude Code, Gemini CLI, Codex)
â”œâ”€â”€ scripts/
â”‚   â””â”€â”€ discover_homelab.py            # Cross-platform (Win/Linux/macOS) read-only discovery CLI (pure Python stdlib)
â”œâ”€â”€ templates/
â”‚   â”œâ”€â”€ config.example.json            # Template for ~/.homelab-architect/config.json
â”‚   â”œâ”€â”€ MASTER_STATE_TEMPLATE.md       # 10-section Master State Document (v1.0.0) skeleton
â”‚   â”œâ”€â”€ AGENT_SYNC_TEMPLATE.md         # Rolling Cross-Agent Sync Log skeleton
â”‚   â”œâ”€â”€ SOP_TEMPLATE.md                # Homelab Architecture Protocol & Change Management V5 SOP
â”‚   â””â”€â”€ CLOUD_COMPANION_PROMPT.md      # System prompt for Gemini Web Gem / Claude Project / ChatGPT Project
â”œâ”€â”€ LICENSE                            # MIT License
â””â”€â”€ README.md
```

---

## Installation

Clone this repository into your agent's global or workspace skills folder:

### 1. Google Antigravity (AGY)
```bash
# Global install (available across all workspaces)
git clone https://github.com/GoJiTa972/homelab-architect-skill.git ~/.gemini/config/skills/homelab-architect
```

### 2. Claude Code
```bash
# Global install
git clone https://github.com/GoJiTa972/homelab-architect-skill.git ~/.claude/skills/homelab-architect
```

### 3. Gemini CLI / Codex / OpenCode
```bash
# Gemini CLI
git clone https://github.com/GoJiTa972/homelab-architect-skill.git ~/.gemini/skills/homelab-architect

# Codex
git clone https://github.com/GoJiTa972/homelab-architect-skill.git ~/.agents/skills/homelab-architect
```

---

## First-Run Setup (Phase 0 Onboarding)

Once installed, open your agent and say:

> **"Initialize my homelab architecture using the homelab-architect skill."**

The agent will:
1. Ask where you want to store your **Master State Document** and **Agent Sync Log** (`Local Markdown`, `Google Docs`, or `Custom MCP/Wiki`).
2. Offer to run the read-only discovery CLI (`scripts/discover_homelab.py`) or walk you through a quick 4-question interview.
3. Generate your personalized **`~/.homelab-architect/config.json`** (kept outside the skill repo so your private IPs, hostnames, and Doc IDs are never committed to Git) along with your **`MASTER STATE DOCUMENT (v1.0.0)`** and **`HOMELAB_AGENT_SYNC`**.

### Running the Discovery CLI Manually (Optional)

You can also run the read-only discovery tool directly with `python3` / `python` or `uv run`:

```bash
# Full discovery (host + storage + services + network neighbors)
python3 scripts/discover_homelab.py full --max-hosts 64 --output ~/.homelab-architect/discovery_report.json

# Individual modules
python3 scripts/discover_homelab.py host --output ~/.homelab-architect/host.json
python3 scripts/discover_homelab.py storage --output ~/.homelab-architect/storage.json
python3 scripts/discover_homelab.py services --output ~/.homelab-architect/services.json
python3 scripts/discover_homelab.py network --max-hosts 64 --output ~/.homelab-architect/network.json

# Laptop-to-NAS remote discovery (agentless TCP service port probe + optional read-only SSH inventory)
python3 scripts/discover_homelab.py remote --max-hosts 16 --hosts 192.168.1.50 --ssh-targets admin@192.168.1.50 --output ~/.homelab-architect/remote.json
```

---

## Setting Up the Cloud Companion (Gemini Web Gem / Claude Project)

Want to brainstorm homelab upgrades from your phone in the Gemini app or Claude web UI while keeping your local CLI agent in sync?

1. Store your `MASTER STATE DOCUMENT` and `HOMELAB_AGENT_SYNC` in **Google Docs** (or a cloud-synced Markdown folder).
2. Create a new **Google Gemini Gem** (or **Claude Project**) and paste the prompt from [`templates/CLOUD_COMPANION_PROMPT.md`](templates/CLOUD_COMPANION_PROMPT.md).
3. Attach your `MASTER STATE DOCUMENT`, `HOMELAB_AGENT_SYNC`, and `SOP` documents to the Gem/Project.
4. Now, whenever you say **`"Sync"`** in either your cloud Gem or your local CLI agent, both agents read and update the shared `HOMELAB_AGENT_SYNC` log and promote permanent changes to your `MASTER STATE DOCUMENT`!

---

## License

Released under the [MIT License](LICENSE).
