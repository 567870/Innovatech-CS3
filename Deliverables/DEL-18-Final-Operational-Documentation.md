# DEL-18 — Final Operational Documentation

**Project:** Innovatech-CS3 (`CS3-MA-NCA`)  
**Target Audience:** Platform & Cloud Engineers (`ino-platform-engineering`) & Support Specialists (`ino-support`)  

---

## 1. Context & Verified System Architecture

This document translates the verified infrastructure (`DEL-01`–`DEL-17`) into actionable procedures for `ino-platform-admins` and `ino-support`, ensuring that any engineer can troubleshoot outages, run lifecycle syncs safely, or rebuild the entire AWS environment from scratch.

- **Ingress:** Public `main-alb` (`HTTP:80`) → `k3s` Worker Nodes (`NodePort 30080`) → `hr-frontend` (Nginx `1.27-alpine`, `:8080`, non-root) → `hr-api` (Flask + Gunicorn, `:5000`, non-root `uid 10001`) → RDS MySQL 8.0 (`db.innovatech.internal:3306`, `labdb`).
- **Lifecycle & Workspaces:** `Scripts/lifecycle.py` reconciles RDS `employees` with AWS IAM Groups (`ino-*`) and Terraform/Ansible Ubuntu 24.04 workspaces (`Scripts/workspaces/`).
- **Observability:** Promtail DaemonSet → `monitoring.innovatech.internal:3100` (Loki `720h` retention); Prometheus (`Monitoring-Server`) → `k3s-nodes:9100` & `k3s.innovatech.internal:30081/metrics`.
- **Storage Justification (`REQ-NCA-P3-13`):** Encrypted `gp3` EBS (`20` GB) for OS/container boot IOPS; RDS MySQL (`20` GB) for ACID relational employee records; S3 (`tf-state-hamdan-2026-lab`) for durable Terraform state.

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

### Runbook 2: Employee Lifecycle Sync Failure (`Dry Run` / `Run Live` / `lifecycle.py`)
1. From the HR Portal UI (logged in as `hr@innovatech.nl`), click **`Dry Run`** first to preview all planned IAM and EC2 workspace changes safely without mutating AWS.
2. Click **`Run Live`** (requires password re-entry) to trigger IAM updates and dispatch full Terraform/Ansible workspace provisioning to `GitHub-Self-Hosted-Runner` via AWS SSM.
3. If an SSM command fails, inspect the command invocation on `GitHub-Self-Hosted-Runner` (`aws ssm get-command-invocation`) or run manually on the runner:
   ```bash
   python3 Scripts/lifecycle.py --mode aws --provision-workspaces --dry-run
   ```
4. Inspect Loki (`{namespace="hr-portal", app="hr-api"} | json`) for `LIFECYCLE_SYNC_*` or `SKIP_UNKNOWN_ROLE` audit events.

> **[SCREENSHOT GUIDE — Paste in Sections 1 & 2]:**
> - **`SS-03`:** AWS Console → RDS → `main-mysql-db` (Connectivity & Security showing `Publicly accessible: No`).
> - **`SS-08` & `SS-10`:** HR Portal UI (`Dry Run` table + `Workspace` IDs) and `kubectl get pods,svc,hpa -n hr-portal -o wide`.

### Runbook 3: Safe Destroy & Full Rebuild (FinOps)
1. **Destroy:** `terraform -chdir=IaC destroy` (permanent data in Git, S3 state, GHCR images, and SSM `SecureString` parameters remains intact).
2. **Rebuild:**
   - Run `terraform -chdir=IaC apply` (~5 min) and wait ~2 min for `innovatech-private-runner` to appear Idle in GitHub.
   - Trigger **Deploy HR Portal to k3s** (`deploy-portal.yml`) in GitHub Actions (~1 min).
   - Verify `curl -sf "http://<main-alb-dns>/health"` returns `{"database":"connected","status":"ok"}`.

---

## 3. Security & Maintenance Summary

- **Zero-SSH Access:** Connect to all EC2 instances strictly via AWS SSM Session Manager; SSH port `22` is closed on all Security Groups.
- **Automated Patching:** `Innovatech-Automated-MultiNode-OS-Patching` (`IaC/09-cicd-and-patching.tf`) runs every Sunday at `03:00 UTC` across `PatchGroup=Innovatech-Fleet`.
- **Backup & Retention:** Loki retains logs for `720h` (30 days); `lifecycle.py` hard-deletes IAM users `30` days after `offboarded_at`.

---

## What Follows Next

With daily operations documented here, `DEL-19` synthesizes the Flavor A performance measurements (`DEL-14`) into strategic, future-oriented optimization advice for Innovatech management.
