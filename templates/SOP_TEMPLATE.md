# SOP: Homelab Architecture Protocol & Change Management (V5)

## 1. Purpose
This Standard Operating Procedure (SOP) defines the operational rules governing all human and AI agent changes to the homelab environment. It works in tandem with the **MASTER STATE DOCUMENT: HOMELAB ARCHITECTURE** and the rolling **HOMELAB AGENT SYNC LOG**.

## 2. Hub & Spoke Operational Model
- **The Hub (Architectural Strategy & State Custody)**:
  - Maintains the `MASTER STATE DOCUMENT` and `HOMELAB_AGENT_SYNC`.
  - Reviews completed troubleshooting sessions ("Spokes"), validates cross-layer impacts, increments semantic version numbers (`vX.Y.Z`), and records historical deltas in Section 8.
- **The Spokes (Focused Technical Execution)**:
  - Execute targeted diagnostics, script deployments, router/firewall tuning, storage maintenance, or container updates.
  - Strictly obey the constraints documented in the `MASTER STATE DOCUMENT`.

## 3. Pre-Mutation Approval Gate
1. Always inspect live state read-only first.
2. Before modifying the `MASTER STATE DOCUMENT`, present the diagnostic summary and proposed document diff to the user unless immediate promotion was explicitly requested.
3. Every promoted update to the `MASTER STATE DOCUMENT` must:
   - Increment the version header (`vX.Y.Z`) and update the `Last Updated` date.
   - Update the relevant active architecture section(s) (Sections 1–7).
   - Prepend a concise delta summary under **Section 8 (Document History)**.
   - Log a sync entry at the top of **`HOMELAB_AGENT_SYNC`** (trimming entries older than the most recent ~15).

## 4. Zero-Assumption & Anti-Hallucination Policy
1. **No Default Paths**: Never assume an app uses standard OS paths if not listed in the Master State Document. Verify via read-only commands first.
2. **Read-Before-Write ("Show Me" Protocol)**: Always read the current config/registry/table state and create a `.bak` copy before mutating.
3. **Mandatory One-Line Rollback**: Every mutating command or config change must be accompanied by an explicit one-line rollback command or exact UI revert path.
4. **Cross-Layer Impact Check**: Explicitly state what other containers, shares, or mounts will be affected before restarting a service, network interface, or USB/storage controller.
5. **Data-Loss Panic Mode**: On any sign of disk drop, pool corruption, or missing files, halt all writes immediately. Never run blind `chkdsk /f` or destructive array commands; pivot to verified backup mounts.
