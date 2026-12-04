# Innovatech CS3 — Project State & Handoff

## Guardrail
- **DO NOT run `terraform apply` or `git push` to CS2's repo yet.** Live CS2 AWS environment must stay intact until next week's cutover.
- Local Git repo is initialized on `main` with no remote attached.

## Folder Structure (`Innovatech CS3/`)
- `Docs/` — Portfolio deliverables (DEL-04 to DEL-08 also in Google Docs)
- `IaC/` — Phase 1 Terraform (`00-providers.tf` through `11-budget.tf`, `monitoring_setup.sh`, `.terraform.lock.hcl`)
- `Scripts/` — Phase 2 Lifecycle & Workspaces (complete & offline-verified)
  - `lifecycle.py` — Dual-mode (`--mode local` / `--mode aws`), `--dry-run`, `--provision-workspaces`, UTC JSON `audit.log`, 100% idempotent
  - `role_matrix.json` — Group-only RBAC under `/innovatech/` (`developers`, `platform-admins`, `hr-staff`, `support`), 30-day GDPR retention
  - `workspaces/` — Ubuntu 24.04 LTS EC2 Terraform + `cloud-init.tftpl` + `ansible/workspace_baseline.yml` (SSM-only, UFW, SSH hardening, role-based packages; `terraform validate` passed)
- `Portal/` — Phase 3 (empty, starting next)
- `Loadtests/` — Phase 4 (upcoming)

## Next Session (Phase 3)
1. **Step 1:** Create `labdb` MySQL 8.0 schema script (`employees` table) inside `Portal/` to bridge Phase 2 (`lifecycle.py`) and Phase 3.
2. **Step 2:** Build the HR Web Portal, Dockerfile, and Kubernetes (`k3s`) manifests.




We are continuing my Innovatech Solutions CS3 project (Fontys HBO-ICT Semester 3, Network & Cloud Automation), which I am building from scratch.

CRITICAL GUARDRAIL:
- My live CS2 AWS environment must stay untouched for one more week. Do NOT instruct me to run `terraform apply` or `git push` to AWS/GitHub yet.
- My local Git repo in `Innovatech CS3/` is initialized on `main` with no remote attached, and Phase 1 + Phase 2 are committed locally.

CURRENT STATE:
- Phase 1 (`IaC/`): Complete Terraform stack (`00-providers.tf` through `11-budget.tf`, `monitoring_setup.sh`, `.terraform.lock.hcl`), staged for next week's cutover.
- Phase 2 (`Scripts/`): Complete and verified offline:
  - `Scripts/lifecycle.py`: Dual-mode (`--mode local` / `--mode aws`), Joiner/Mover/Soft Leaver/30-day GDPR Hard Leaver, `--dry-run`, `--provision-workspaces`, UTC JSON `audit.log`, 100% idempotent.
  - `Scripts/role_matrix.json`: Group-only RBAC under `/innovatech/` (`developers`, `platform-admins`, `hr-staff`, `support`).
  - `Scripts/workspaces/`: Per-employee Ubuntu 24.04 LTS EC2 Terraform + `cloud-init.tftpl` + `ansible/workspace_baseline.yml` (SSM-only, UFW, SSH hardening, role-based packages; `terraform validate` passed).
- Portfolio Docs: DEL-04 to DEL-08 are already written and saved in Google Docs ("DEL-04 to DEL-08 — Phase 2: Employee Lifecycle & Digital Workspaces (Innovatech CS3)").

TODAY'S GOAL (Phase 3 inside `Portal/`):
1. Step 1: Create the `labdb` MySQL 8.0 schema initialization script (`employees` table) so it bridges `Scripts/lifecycle.py` and the HR Web Portal.
2. Step 2: Build the HR Web Portal, Dockerfile, and Kubernetes (`k3s`) manifests, and test them locally/offline first.

Keep answers direct, technical, and tailored to Windows PowerShell. Let's start with Phase 3, Step 1.