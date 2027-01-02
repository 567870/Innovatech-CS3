# DEL-18 — Final Operational Documentation

**Project:** Innovatech-CS3 (`CS3-MA-NCA`)  
**Target Audience:** Platform & Cloud Engineers (`ino-platform-engineering`) & Support Specialists (`ino-support`)  

---

## 1. Context & Verified System Architecture

This document translates the verified infrastructure (`DEL-01`–`DEL-17`) into actionable procedures for `ino-platform-engineering` and `ino-support`, ensuring that any engineer can troubleshoot outages, run lifecycle syncs safely, or rebuild the entire AWS environment from scratch.

- **Ingress:** Public `main-alb` (`HTTP:80`) → `k3s` Worker Nodes (`NodePort 30080`) → `hr-frontend` (Nginx `1.27-alpine`, `:8080`, non-root) → `hr-api` (Flask + Gunicorn, `:5000`, non-root `uid 10001`) → RDS MySQL 8.0 (`db.innovatech.internal:3306`, `labdb`).
- **Lifecycle, Workspaces & Notifications:** `Scripts/lifecycle.py` reconciles RDS `employees` with AWS IAM Groups (`ino-*`) and Terraform/Ansible XFCE4+xRDP Ubuntu 24.04 workspaces (`Scripts/workspaces/`); `hr-api` dispatches onboarding Welcome Emails via **AWS SES (`eu-central-1`)** during `Run Live` using `/innovatech/cs3/ses_from_email` (injected into `hr-smtp-secret` by `deploy-portal.yml`).
- **Observability:** Promtail DaemonSet → `monitoring.innovatech.internal:3100` (Loki `720h` retention); Prometheus (`Monitoring-Server`) → `k3s-nodes:9100` & `k3s.innovatech.internal:30081/metrics`.

### Storage Justification & Comparative Trade-Off (`REQ-NCA-P3-13`)

| Workload / Data Type | Chosen AWS Storage | Why Selected (Performance, Cost & Data Characteristics) | Alternatives Considered & Rejected |
| :--- | :--- | :--- | :--- |
| **EC2 OS, `k3s` Pods & Employee Workspaces** | **Encrypted EBS `gp3` (`20` GB)** | Low-latency block IOPS (`3,000` baseline IOPS included) at lower cost than `gp2`, encrypted at rest, ephemeral/recreatable via IaC. | **Amazon EFS** rejected for OS/root disks due to higher latency and `$0.30/GB-mo` cost vs. `~$0.08/GB-mo` `gp3`. |
| **HR Employee Records (`employees` table)** | **RDS MySQL 8.0 (`20` GB encrypted `gp3`)** | ACID transactions, strict relational schema shared by HR Portal + `lifecycle.py`, multi-AZ subnet isolation, automated backups outside `k3s` nodes. | **SQLite / container volume** rejected because pod restarts or multi-node scheduling would risk split/lost HR data. |
| **Terraform State (`IaC` & `workspaces`)** | **Amazon S3 (`tf-state-hamdan-2026-lab`)** | Durable (`99.999999999%`), versioned object storage outside Terraform destroy scope enabling 100% rebuild repeatability. | **Local `.tfstate` files** rejected due to loss risk and CI/CD runner concurrency issues. |
| **Loki Log Chunks (Lab vs. Production)** | **Local EBS (`720h` compactor in lab)** → **S3 (`production` advice)** | Fits lab budget (`$0` extra S3 request fees) with strict 30-day GDPR deletion (`retention_period: 720h`). For Sendcloud production (`650+` staff), offload chunks to S3 + lifecycle expiry rules for infinite scalability. | **EFS / CloudWatch Logs** rejected for lab cost (`CloudWatch` per-GB ingestion + storage fees exceed self-hosted Loki). |

---

## 2. Operational Runbooks

### Runbook 1: HR Portal Outage / `502` or `/health` Failing
1. Check ALB target health & `k3s` pods via SSM on `k3s-Server`:
   ```bash
   kubectl get pods,svc,hpa -n hr-portal -o wide
   kubectl logs -n hr-portal -l app=hr-api --tail=50
   ```
2. Verify RDS connectivity & secret existence:
   ```bash
   kubectl get secret hr-db-secret -n hr-portal
   curl -i http://127.0.0.1:30080/health
   ```
3. If `hr-db-secret` is missing or stale, re-run **Deploy HR Portal to k3s** (`deploy-portal.yml`) to re-fetch `/innovatech/cs3/db_password` from SSM.

### Runbook 2: Employee Lifecycle Sync Failure & Welcome Email Delivery (`Dry Run` / `Run Live`)
1. From the HR Portal UI (logged in as `hr@innovatech.nl`), fill **Onboard New Employee** on the left (domain suffix `@innovatech.nl` is locked; optional `Private Email` receives credentials on live sync). Clicking **Add Employee** saves to RDS only without sending email.
2. Click **`Dry Run`** first to preview all planned IAM, EC2 workspace, and **`PREVIEW_WELCOME_EMAIL`** actions without mutating AWS or sending emails.
3. Click **`Run Live`** (requires password re-entry) to trigger IAM updates, dispatch Terraform/Ansible XFCE4+xRDP workspace provisioning to `GitHub-Self-Hosted-Runner`, issue fresh one-time passwords, and deliver AWS SES Welcome Emails (`WELCOME_EMAIL_SENT` / `WELCOME_EMAIL_FAILED`).
4. Offboarding or rehiring employees opens in-portal confirmation modals (`#offboardModal` / `#rehireConfirmModal`); offboarded accounts enter `Offboarding` (`vertrekt`) with immediate login revocation and move to the **Archive** tab (`uit_dienst`) after `Run Live` completes. Editing a provisioned employee's `Work Email` queues the prior identity in `pending_cleanup_emails` so `lifecycle.py` removes the stale IAM user and Terraform workspace cleanly (`CLEANUP_STALE_IAM_USER` / `CLEANUP_STALE_WORKSPACE`).
5. Each employee uses **one personal password** for both the HR Portal and their Ubuntu XFCE4/xRDP desktop (`Username: <slug>`): `Portal/api/app.py` generates both the portal PBKDF2 `password_hash` and a one-way glibc `$6$` SHA-512 shadow hash (`linux_password_hash`) in RDS before `Run Live` starts (zero plaintext stored in RDS or SSM). `Scripts/lifecycle.py` passes `linux_password_hash` directly to Terraform (with an isolated random one-time hash fallback only for legacy rows lacking `linux_password_hash` — never `DB_PASSWORD`) so `cloud-init` sets the Linux shadow password directly, and password changes/resets push the updated `$6$` hash to running workspaces via SSM. Before flipping RDS `status` to `'actief'`, `lifecycle.py` verifies `ufw`, `xrdp`, and `/var/lib/innovatech-workspace-ready.json` via SSM (`wait_until_hardened`).
6. If an SSM command or SES delivery fails, inspect the Sync Results panel (`auto-hides in 30s`), check `/innovatech/cs3/ses_from_email` + SES verified identities in `eu-central-1` (required in SES Sandbox), or run dry-run on the runner:
   ```bash
   python3 Scripts/lifecycle.py --mode aws --provision-workspaces --dry-run
   ```
7. Inspect Loki (`{namespace="hr-portal", app="hr-api"} | json`) for `LIFECYCLE_SYNC_*`, `WELCOME_EMAIL_*`, or `SKIP_UNKNOWN_ROLE` audit events.

> **[SCREENSHOT GUIDE — Paste in Sections 1 & 2]:**
> - **`SS-03`:** AWS Console → RDS → `main-mysql-db` (Connectivity & Security showing `Publicly accessible: No`).
> - **`SS-08` & `SS-10`:** Updated Glass & Slate HR Portal UI (Vertical Split, `Dry Run` / `WELCOME_EMAIL_SENT`, `@innovatech.nl` domain lock, `Workspace` IDs) and `kubectl get pods,svc,hpa -n hr-portal -o wide`.

### Runbook 3: Safe Destroy & Full Rebuild (FinOps)
1. **Pre-Destroy Cleanup (Mandatory):**
   - Offboard all active employees via the HR Portal (**Offboard → Run Live**) or run `terraform destroy` inside `Scripts/workspaces/` for active workspace states first; otherwise, orphaned workspace EC2 ENIs in `private_web_1a` will block `Main-VPC` deletion.
   - *(Optional)* Export employee records via `mysqldump` before destroying if you need to preserve historical test rows.
2. **Destroy:** Run `terraform -chdir=IaC destroy`.
   - **What persists:** Source code in Git, Terraform state in S3 (`tf-state-hamdan-2026-lab`), container images in GHCR, and KMS-encrypted secrets in AWS SSM Parameter Store remain intact.
   - **What is wiped:** All EC2 instances, VPC networking, and **`main-mysql-db` (RDS)** are deleted (`skip_final_snapshot = true` is set intentionally for FinOps to prevent ongoing paid snapshot storage charges in the academic lab).
3. **Rebuild:**
   - Run `terraform -chdir=IaC apply` (~5 min) and wait ~2 min for `innovatech-private-runner` to appear Idle in GitHub.
   - Trigger **Deploy HR Portal to k3s** (`deploy-portal.yml`) in GitHub Actions (~1 min), which triggers `app.py`'s `init_schema()` to recreate the `employees` schema automatically in the fresh RDS instance.
   - Verify `curl -sf "http://<main-alb-dns>/health"` returns `{"database":"connected","status":"ok"}`.

---

## 3. Security & Maintenance Summary

- **Zero-SSH Access:** Connect to all EC2 instances strictly via AWS SSM Session Manager; SSH port `22` is closed on all Security Groups.
- **Automated Patching:** `Innovatech-Automated-MultiNode-OS-Patching` (`IaC/09-cicd-and-patching.tf`) runs every Sunday at `03:00 UTC` across `PatchGroup=Innovatech-Fleet`.
- **Backup & Retention:** Loki retains logs for `720h` (30 days); `lifecycle.py` hard-deletes IAM users `30` days after `offboarded_at`.

---

## What Follows Next

With daily operations documented here, `DEL-19` synthesizes the Flavor A performance measurements (`DEL-14`) into strategic, future-oriented optimization advice for Innovatech management.
