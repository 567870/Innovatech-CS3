# Innovatech CS3 — Project State & Handoff

**Last Updated:** 2027-01-02 (Live Verification: Post-Auth `k6`, Role-App Isolation, Node/DB Failure, Loki `720h`, `DEL-18` Storage Matrix)
**AWS Region:** `eu-central-1` (Frankfurt)
**Local Environment:** macOS (`zsh`) at `~/Projects/Innovatech-CS3`
**Academic Track:** Fontys HBO-ICT MA-NCA — Associate Degree (AD) | **Flavor A:** Infrastructure Performance Engineer

---

## Current Status Summary

| Phase | Scope | Deliverables | Plan / Repo Status |
| :--- | :--- | :--- | :--- |
| **Phase 1** | AWS Foundation, VPC, Multi-AZ `k3s`, KMS RDS, Monitoring, Runner | `DEL-01` – `DEL-03` | Complete (`.docx` files in `Deliverables/`, IaC in `IaC/`) |
| **Phase 2** | Employee Lifecycle (`lifecycle.py`) & Digital Workspaces | `DEL-04` – `DEL-08` | Complete (`.docx` files in `Deliverables/`, scripts in `Scripts/`) |
| **Phase 3 (Days 7–8)** | 3-Tier HR Portal, `k3s` Manifests, Zero Trust, RBAC, Promtail -> Loki | `DEL-09` – `DEL-11` | `.docx` files in `Deliverables/` & live manifests in `Portal/` |
| **Phase 3 (Day 8)** | API Documentation | `DEL-12` | **Documented in Repo** (`Deliverables/DEL-12-API-Documentation.md`) |
| **Phase 3 (Day 9)** | Flavor A: Automated Performance & Load Testing Suite (`k6`) + CI/CD + Baseline Telemetry | `DEL-13` | **Live Verified (`baseline.js`)** (`p(95)=22.07ms`, `0.00%` errors, `107.7 req/s`, HPA `2→5` pods) |
| **Phase 4 (Week 4)** | Stress Tests, Design for Failure, Security Proofs (`DEL-14`, `DEL-15`) | `DEL-14` – `DEL-15` | **Drafted & Live Verified** (`DEL-14-Test-Plan-and-Results.md`, `DEL-15-Security-Implementation-Report.md`) |
| **Phase 4 (Week 4)** | Monitoring Dashboards, Cost Report, Runbooks, Flavor A Advisory | `DEL-16` – `DEL-19` | **Complete** (`DEL-16`–`DEL-19` in `Deliverables/`, `Monitoring/innovatech-cs3-dashboard.json`, live Prometheus rules) |
| **Phase 4 (Week 4)** | Individual Reflection (AD), Git Export & Final Presentation | `DEL-20` | **Not Started** (Final Step) |

---

## Persistent Tracking & Context Files

- `AGENTS.md` — Master project instructions, official AD Learning Outcomes (`LO1`–`LO6`), audit rules, and safety guidelines.
- `ARCHITECTURE-DECISIONS.md` — **Single source of truth** for the unified solution story, CS2→CS3 on-premise transition, consistent naming/diagrams, ADRs with comparison criteria, and planning steering log.
- `PROJECT_STATE.md` — This file (current status, repo map, rebuild flow, next steps).
- `LEARNING-OUTCOMES-TRACKER.md` — **Single source of truth for Learning Outcome mappings** (`DEL-01`–`DEL-20` → `LO1`–`LO6`), full 15-field Traceability Matrix, and Development-oriented Feedback Scale log. *(Per project decision, individual `DEL-XX.docx` files remain free of inline LO tags; all LO linking lives exclusively in `LEARNING-OUTCOMES-TRACKER.md`.)*
- `REQUIREMENTS-TRACKER.md` — Verbatim `REQ-NCA-P3-01` through `REQ-NCA-P3-13` + Flavor A traceability table.

---

## Repository Structure

- `IaC/` — Terraform (`00-providers.tf` – `11-budget.tf`, `monitoring_setup.sh`, `runner_setup.sh`, `03-security.tf` with least-privilege `cs3-k3s-read-db-password`).
- `Scripts/` — Phase 2 Lifecycle engine (`lifecycle.py`, `role_matrix.json`) and Digital Workspaces (`workspaces/` + Ansible baseline).
- `Portal/` — Phase 3 3-tier HR Self-Service Portal:
  - `Portal/api/` — Non-root Flask + PyMySQL API (`/health`, `/metrics`, server-side `X-Portal-Role` RBAC prototype, UTC JSON audit logs). Schema aligned with `Scripts/lifecycle.py` (`name`/`email` `VARCHAR(255)`, `department`/`workspace_id` `VARCHAR(100)`).
  - `Portal/frontend/` — Non-root Nginx 1.27-alpine reverse proxy (`:8080`) + Vanilla HTML/JS UI.
  - `Portal/k8s/` — `00-namespaces.yaml`, `01-api.yaml`, `02-frontend.yaml`, `03-hpa.yaml` (2–6 pods @ 75% CPU), `04-networkpolicies.yaml` (default-deny + Zero Trust), `05-rbac-dev.yaml` (`dev-readonly-user`), `06-promtail.yaml` (DaemonSet shipping logs to `monitoring.innovatech.internal:3100`).
- `.github/workflows/` — `cs3-ci.yml` (`actions/checkout@v4`), `build-portal-images.yml` (native `amd64` GHCR builds), and `deploy-portal.yml` (1-click repeatable SSM CD pulling `DB_PASSWORD` from SSM Parameter Store).
- `Deliverables/` — Official Excel tracker (`CS3 Project Plan & Deliverable Tracker - Innovatech (Sendcloud).xlsx`), `DEL-01` – `DEL-11` `.docx` files, and `Diagrams/`.
- `Opdracht/` — Official Fontys assignment, business context, requirements, and Flavor A documents.
- `Loadtests/` — Flavor A `k6` suite (`baseline.js`, `stress.js`, `README.md`) wired to `.github/workflows/loadtest-k6.yml`.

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

## Known Security & Technical Notes (From Read-Only Audit)

- **Portal Authentication (Remediated `REQ-NCA-P3-10`):** `Portal/api/app.py` now enforces signed `HMAC-SHA256` Bearer tokens via `POST /api/auth/login` + password re-entry on `Run Live` (`HTTP 401`/`403` verified live; OIDC/Keycloak documented as production target).
- **Runner IAM Role (Remediated `REQ-NCA-P3-09`):** Replaced `AdministratorAccess` on `github-runner-role` in `IaC/03-security.tf` with inline policy `github-runner-least-privilege` (`terraform apply` complete; live allowed + `AccessDenied` proofs verified in `DEL-15` Proof 6).
- **TLS/HTTPS & CoreDNS HA:** `alb_sg` opens TCP `443` while `aws_lb_listener` serves HTTP `:80`; `k3s` default `coredns` runs `1` replica (SPOF observed during `k3s-Agent-1b` failure test, documented in `DEL-14`/`DEL-19`).
- **Local Secret Hygiene:** `IaC/terraform.tfvars` is gitignored and untracked; never commit or expose its values.

---

## Immediate Next Steps

1. **Step 2 (Completed locally — apply on next rebuild/deploy):** Added 30-day GDPR retention (`limits_config.retention_period: 720h` + `compactor`) to Loki in `IaC/monitoring_setup.sh`, separated internal `hr-api` `/metrics` onto Nginx `:8081` / NodePort `30081` (`monitoring_sg` only), and added Prometheus scrape job `hr-api`.
2. **Step 3 (Live Verified — Phase 3 Complete):** `DEL-12-API-Documentation.md`, `Loadtests/` (`baseline.js`, `stress.js`), and `.github/workflows/loadtest-k6.yml` deployed & verified live (`k6` 50-VU baseline passed: `100%` checks, `p(95)=22.07ms`, `0.00%` errors, `107.71 req/s`, `hr-api` Prometheus target `up`, HPA scaled `2 → 5` pods).
3. **MS3 Teacher Feedback Action Items (Before Post-Holiday LU1/LU2 Demo):**
   - Fix diagram vs. table naming/cluster-layout mismatches and replace `"air-gapped"` DB terminology with `"isolated private subnet"`.
   - Explain why CS2 on-premise was omitted in CS3 (or re-integrate it).
   - Ensure `DEL-08` and **Proftaak** contribution are included in the submitted portfolio, add narrative coherence (Toegankelijkheid), process diagrams, comparison criteria, and planning-steering evidence.
   - Prepare live demo & oral defense for LU1 and LU2 (including *"how does the portal know who the user is?"*).
4. **Step 4C (Final Step — `DEL-20`):** Complete AD Individual Reflection (`LO6`) + Presentation when ready.
