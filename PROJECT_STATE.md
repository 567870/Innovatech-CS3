cd ~/Projects/Innovatech-CS3

cat << 'EOF' > PROJECT_STATE.md
# Innovatech CS3 — Project State & Handoff

**Last Updated:** 2026-12-11 (Week 3, Day 9)
**AWS Region:** `eu-central-1` (Frankfurt)
**Local Environment:** macOS (`zsh`) at `~/Projects/Innovatech-CS3`

---

## Current Status Summary

| Phase | Scope | Deliverables | Status |
| :--- | :--- | :--- | :--- |
| **Phase 1** | AWS Foundation, VPC, Multi-AZ `k3s`, KMS RDS, Monitoring, Runner | `DEL-01` – `DEL-03` | Complete |
| **Phase 2** | Employee Lifecycle (`lifecycle.py`) & Digital Workspaces | `DEL-04` – `DEL-08` | Complete (Google Doc saved) |
| **Phase 3 (Days 7–8)** | 3-Tier HR Portal, `k3s` Manifests, Zero Trust, RBAC, Promtail -> Loki, API Docs | `DEL-09` – `DEL-12` | Live verified & drafted in Google Doc (paste screenshots `SS-01` – `SS-06`) |
| **Phase 3 (Day 9)** | Flavor A: Automated Performance & Load Testing Suite (`k6`) + CI/CD + Baseline Telemetry | `DEL-13` | **Next Up** |
| **Phase 4 (Week 4)** | Full Breaking-Point Stress Tests, Failure Drills, Security/Monitoring/Cost Reports, Runbooks, Flavor A Advisory | `DEL-14` – `DEL-20` | Protected for Week 4 (do not start early) |

---

## Repository Structure

- `IaC/` — Terraform (`00-providers.tf` – `11-budget.tf`, `monitoring_setup.sh`, `runner_setup.sh`, `03-security.tf` with least-privilege `cs3-k3s-read-db-password`).
- `Scripts/` — Phase 2 Lifecycle engine (`lifecycle.py`, `role_matrix.json`) and Digital Workspaces (`workspaces/` + Ansible baseline).
- `Portal/` — Phase 3 3-tier HR Self-Service Portal:
  - `Portal/api/` — Non-root Flask + PyMySQL API (`/health`, `/metrics`, server-side `X-Portal-Role` RBAC, UTC JSON audit logs).
  - `Portal/frontend/` — Non-root Nginx 1.27.5 reverse proxy (`:8080`) + Vanilla HTML/JS UI.
  - `Portal/k8s/` — `00-namespaces.yaml`, `01-api.yaml`, `02-frontend.yaml`, `03-hpa.yaml` (2–6 pods @ 75% CPU), `04-networkpolicies.yaml` (default-deny + Zero Trust), `05-rbac-dev.yaml` (`dev-readonly-user`), `06-promtail.yaml` (DaemonSet shipping logs to `monitoring.innovatech.internal:3100`).
- `.github/workflows/` — `build-portal-images.yml` (native `amd64` GHCR builds) and `deploy-portal.yml` (1-click repeatable SSM CD pulling `DB_PASSWORD` from SSM Parameter Store).
- `Loadtests/` — Upcoming for `DEL-13` (`k6` baseline + stress scripts + `.github/workflows/loadtest-k6.yml`).

---

## 100% Destroy / Rebuild Repeatability

Everything permanent lives outside Terraform destroy scope:
- Git repo + S3 remote state
- GHCR images: `ghcr.io/567870/innovatech-hr-api:latest` & `ghcr.io/567870/innovatech-hr-frontend:latest`
- SSM `SecureString` parameters: `/innovatech/cs3/github_runner_pat` & `/innovatech/cs3/db_password`

**Rebuild flow (full details in Google Doc: "Innovatech CS3 — Safe Destroy & Full Rebuild Runbook"):**
1. `terraform -chdir=IaC apply` (~5 min) + wait ~2 min for `innovatech-private-runner` to show **Idle** in GitHub.
2. GitHub Actions -> **Innovatech CS3 - Deploy HR Portal to k3s** -> **Run workflow** (~1 min).
3. Fetch new `main-alb` DNS URL and confirm `curl -s "$ALB_URL/health"` returns `{"database":"connected","status":"ok"}`.

---

## Portfolio Docs (Google Drive)

- **Phase 2:** `DEL-04 to DEL-08 — Phase 2: Employee Lifecycle & Digital Workspaces (Innovatech CS3)`
- **Phase 3:** `DEL-09 to DEL-13 — Phase 3: HR Self-Service Portal, Logging & Flavor A (Innovatech CS3)`
- **Runbook:** `Innovatech CS3 — Safe Destroy & Full Rebuild Runbook`

---

## Immediate Next Steps

1. Paste screenshots `SS-01` – `SS-06` into the Phase 3 Google Doc (before tearing down AWS, or right after next rebuild).
2. Add 30-day GDPR retention (`limits_config.retention_period: 720h` + compactor) to Loki in `IaC/monitoring_setup.sh` so IaC matches `DEL-11`.
3. Complete **DEL-13 (`W3-D9-T1` – `W3-D9-T3`)**: create `Loadtests/` (`k6` baseline 50 VUs with `p(95) < 500ms` & `< 1%` errors + stress ramp), wire `.github/workflows/loadtest-k6.yml`, run baseline with Grafana telemetry, and append `DEL-13` to close Phase 3 at 100%.
EOF

git add PROJECT_STATE.md
git commit -m "docs: update PROJECT_STATE.md to reflect Phase 3 DEL-09 to DEL-12 completion and rebuild flow"
git push