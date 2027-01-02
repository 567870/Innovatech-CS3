# DEL-14 — Test Plan & Verified Execution Results

**Project:** Innovatech-CS3 (`CS3-MA-NCA`) — Automated Employee Lifecycle & HR Self-Service Platform  
**Environment:** AWS `eu-central-1` (Frankfurt) — Multi-AZ `k3s` + RDS MySQL 8.0 (`db.t3.micro`) + `main-alb`  
**Date Executed:** 2027-01-01 – 2027-01-02  

---

## 1. Context, Scope & Methodology

Following the API contract (`DEL-12`) and the automated `k6` pipeline setup (`DEL-13`), building an infrastructure is not enough — we must **prove** under real load and simulated failure that it meets Innovatech's requirements (`p(95) < 500ms`, `< 1%` error rate under normal baseline load, zero-downtime self-healing, and bottleneck identification under stress). The flow below summarizes how `k6` traffic exercises the `k3s` HPA and Prometheus telemetry during these tests:

```mermaid
flowchart LR
    K6["k6 / Browser"] -->|25 -> 300 VUs| ALB["main-alb"]
    ALB --> FE["hr-frontend (2 pods)"]
    FE --> API["hr-api (HPA: 2 -> 6 pods)"]
    API -->|TCP :3306| RDS[("main-mysql-db")]
    API -->|HTTPS :443| SES["AWS SES + SSM Runner"]
    API -->|Metrics :30081| Prom["Prometheus"]
```

---

## 2. Executed Test Cases & Actual Results

### TC-01: Baseline Performance & Functional API Verification (`Loadtests/baseline.js`)
- **Command / Method:** `k6 run Loadtests/baseline.js` from private VPC runner (`i-052512f39d2e5890d`) against `http://main-alb-1701791123.eu-central-1.elb.amazonaws.com`
- **Profile (Initial Run, `2027-01-01`):** `25 → 50 VUs` over `80s` (`UI /`, `GET /health`, `GET /api/employees`, and unauthenticated negative RBAC check)
- **Actual Result:** **PASSED (`exit code 0`)**
  - **Checks:** `100.00%` (`10,790 / 10,790` passed)
  - **Total HTTP Requests:** `8,632` (`107.71 req/s`, `2,158` iterations)
  - **Error Rate (`http_req_failed`):** `0.00%` (`0 / 8,632`; threshold `< 1%`)
  - **Latency (`http_req_duration`):** `avg = 12.29ms`, `p(90) = 16.68ms`, **`p(95) = 22.07ms`** (threshold `< 500ms`), `max = 289.55ms`
  - **Kubernetes HPA Behavior:** `hr-api-hpa` automatically scaled `hr-api` from `2` to `5` replicas (`MAXPODS = 6`) during/after baseline load.
- **Post-Auth Baseline Run (`2027-01-02`):** Re-executed `k6 run Loadtests/baseline.js` after adding cryptographic `POST /api/auth/login` Bearer tokens: **`100.00%`** checks (`10,691 / 10,691`, including `setup login 200` and `unauthenticated returns 401`), **`8,553`** requests (`105.69 req/s`), **`0.00%`** errors (`0 / 8,553`), **`p(95) = 36.65ms`** (`avg = 14.39ms`, `max = 497.63ms`).

> **[SCREENSHOT GUIDE — `SS-12` (Paste Below TC-01 & TC-02)]:**
> - Capture the terminal / GitHub Actions `loadtest-k6.yml` `k6` summary table (`p(95)`, `http_req_failed`, `checks`) alongside `kubectl get hpa -n hr-portal` showing `2 → 5` (Baseline) and `6/6` replicas (Stress).

### TC-02: Flavor A Breaking-Point Stress Test (`Loadtests/stress.js`)
- **Command / Method:** `k6 run Loadtests/stress.js` against `http://main-alb-1701791123.eu-central-1.elb.amazonaws.com`
- **Profile:** `50 → 100 → 200 → 300 VUs` over `140s` (`GET /health`, `GET /api/employees` as `hr-admin`)
- **Actual Result:** **EXECUTED — SLA BREACH / BOTTLENECK IDENTIFIED**
  - **Checks:** `99.72%` (`29,850 / 29,932` passed; `40` failures on `/health`, `42` failures on `/api/employees`)
  - **Total HTTP Requests:** `29,932` (`213.55 req/s`, `14,966` iterations)
  - **Error Rate (`http_req_failed`):** `0.27%` (`82 / 29,932`)
  - **Latency (`http_req_duration`):** `avg = 367.75ms`, `p(90) = 656.22ms`, **`p(95) = 1.47s`** (crossed `< 500ms` baseline SLA), `max = 11.22s`
  - **Server Wait (`http_req_waiting`):** `avg = 367.68ms`, `p(95) = 1.47s` (accounts for >99% of total request duration)
  - **Kubernetes HPA Behavior:** `hr-api-hpa` hit maximum capacity: `cpu: 137%/75%`, `REPLICAS: 6/6` (`MAXPODS = 6`).
  - **Bottleneck Analysis:** Because `http_req_waiting` accounts for almost the entire latency (`367.68ms` of `367.75ms`) while `hr-api` hit `137%` CPU at max `6` replicas, the primary bottleneck is **API compute saturation (`300m` CPU limit, Gunicorn `-w 1 --threads 4`) combined with opening a fresh `pymysql.connect()` TCP/auth handshake on every HTTP request** (no DB connection pooling).

### TC-03: Design for Failure — Pod Termination & Zero-Downtime Recovery
- **Command / Method:** Deleted live pod `hr-api-797c55dc46-2762t` (`kubectl delete pod ... -n hr-portal --wait=false`), immediately queried `http://127.0.0.1:30080/health`, and observed `kubectl rollout status`.
- **Actual Result:** **PASSED**
  - **Immediate `/health` during pod termination:** `{"database":"connected","status":"ok"}` (zero service interruption)
  - **Self-Healing:** Kubernetes Deployment controller automatically scheduled and brought replacement pod `hr-api-797c55dc46-b8mk9` to `1/1 Running` (`0` restarts) within `18s`.

> **[SCREENSHOT GUIDE — `SS-13` (Paste Below TC-03)]:**
> - Capture the SSM terminal output showing `kubectl delete pod`, immediate `{"database":"connected","status":"ok"}`, and the replacement pod reaching `1/1 Running`.

### TC-04: Central Observability & Telemetry Verification (`REQ-NCA-P3-11`)
- **Method:** Queried Prometheus `/api/v1/targets` and `sum(hr_api_requests_total)` on `Monitoring-Server` (`i-06c35352cc368053c`) via AWS SSM.
- **Actual Result:** **PASSED**
  - All targets `up`: `hr-api -> up`, `k3s-nodes -> up` (3 nodes), `monitoring-node -> up`, `prometheus -> up`.
  - `sum(hr_api_requests_total)` incremented from `306` to `1070` during live testing.

### TC-05: End-to-End Portal → Lifecycle → AWS IAM & Ubuntu EC2 Workspace Provisioning / Teardown
- **Method:** Signed into the HR Portal (`hr@innovatech.nl`), executed `Dry Run` (`POST /api/lifecycle/run`), then confirmed password in `Run Live` (dispatching `Scripts/lifecycle.py --mode aws --provision-workspaces` to `GitHub-Self-Hosted-Runner` via SSM).
- **Actual Result:** **PASSED**
  - **Joiner Provisioning (`ws-daan-bakker`):** Created AWS IAM User + groups (`ino-all-employees`, `ino-engineering`), provisioned Ubuntu 24.04 EC2 `i-0d93555ada411a105` (`10.0.10.32`), and updated RDS `status = 'actief'` + `workspace_id`.
  - **Leaver Teardown + Second Joiner (`ws-baba-ghanoush`):** Offboarding `daan.bakker` terminated `i-0d93555ada411a105` (`terminated`), while onboarding a `customer-support` user provisioned `i-00b5f32b7c4577fe1` (`10.0.10.121`) with `{"role": "customer-support", "baseline": "hardened", "status": "ready"}`.

> **[SCREENSHOT GUIDE — `SS-08` & `SS-10` (Paste Below TC-05)]:**
> - **`SS-08`:** Glass & Slate HR Portal UI (vertical split: `Onboard New Employee` with locked `@innovatech.nl` suffix on the left; `Identity & Access Sync` with `Dry Run` / `WELCOME_EMAIL_SENT` + `Active Employee Directory` with real `i-...` Workspace IDs on the right; `System Online` badge & account cluster in header).
> - **`SS-10`:** `kubectl get pods,svc,hpa,networkpolicy -n hr-portal -o wide` and EC2 Console showing `ws-...` workspace instance.

### TC-06: Workspace Cross-Role Application Isolation (`App 1 vs. App 2` — `REQ-NCA-P3-03`)
- **Method:** Provisioned two contrasting employees via Portal `Run Live` (`test.devops@innovatech.nl` as `software-engineer` → `i-0659680fd67306a63`; `test.hr@innovatech.nl` as `hr-specialist` → `i-0305c217f41137970`), verified binaries, `ufw`, and `sshd -T` via AWS SSM after Ansible completion, and offboarded both back to `terminated`.
- **Actual Result:** **PASSED**
  - **App 1 (`software-engineer` — `ws-test-devops`, `i-0659680fd67306a63`):** `git` (`/usr/bin/git`), `docker` (`/usr/bin/docker`), `code` (`/usr/bin/code`) **INSTALLED**; `terraform`, `kubectl`, `aws`, `libreoffice`, `chromium-browser` **NOT_INSTALLED**; `ufw: active`; `sshd -T`: `permitrootlogin no`, `passwordauthentication no`, `x11forwarding no`; marker `{"employee": "test-devops", "role": "software-engineer", "baseline": "hardened", "status": "ready"}`.
  - **App 2 (`hr-specialist` — `ws-test-hr`, `i-0305c217f41137970`):** `libreoffice` (`/usr/bin/libreoffice`), `chromium-browser` (`/usr/bin/chromium-browser`) **INSTALLED**; `docker`, `code`, `terraform`, `kubectl`, `aws` **NOT_INSTALLED** *(base `git` ships in Canonical Ubuntu 24.04 AMI)*; `ufw: active`; `sshd -T` hardened; marker `{"employee": "test-hr", "role": "hr-specialist", "baseline": "hardened", "status": "ready"}`.
  - **Clean Teardown:** Offboarded both test employees (`Run Live`); both instances reached `terminated`.

### TC-07: Worker Node Failure, CoreDNS Discovery & RDS Persistence (`REQ-NCA-P3-04`)
- **Method:** Stopped worker node `k3s-Agent-1b` (`i-04b09ab2e7c0cc011` / `ip-10-0-11-68`, which hosted `hr-api-787c875cdd-wmjwl`) while probing `http://main-alb.../health`, inspected cluster events, restarted `k3s-Agent-1b`, ran `kubectl rollout restart deployment/hr-api -n hr-portal`, and queried live RDS `DESCRIBE employees` + `ROW_COUNT`.
- **Actual Result:** **RECOVERED AUTOMATICALLY — SINGLE-REPLICA SPOF IDENTIFIED**
  - **During Node Outage (`ip-10-0-11-68: NotReady`):** `6` health probes returned `HTTP 504` (`2x`) then `HTTP 502` (`4x`, `nginx/1.27.5`), and surviving pod `hr-api-787c875cdd-84pm4` restarted once (`Readiness probe failed: context deadline exceeded` / `503`).
  - **Root Cause Captured (`kubectl get pods -n kube-system -o wide`):** Default `k3s` **`coredns-b665f9f77-6wpn4` runs as `1` replica** and was scheduled on `ip-10-0-11-68` (`k3s-Agent-1b`), so losing that node temporarily broke internal DNS (`db.innovatech.internal`) cluster-wide. *(Fed directly into `DEL-19` recommendation to run `>= 2` CoreDNS replicas with cross-AZ anti-affinity.)*
  - **Recovery & DB Persistence:** Once `k3s-Agent-1b` restarted, all `3` nodes returned `Ready`, `coredns`/`hr-api`/`hr-frontend` healed automatically, and after `kubectl rollout restart deployment/hr-api`, `/health` returned `{"database":"connected","status":"ok"}` with all **`6`** `employees` rows intact (`DESCRIBE employees` confirmed persistent pre-upgrade columns `name varchar(120)`, `email varchar(150)`, `workspace_id varchar(50)`).

### TC-08: Live Loki `720h` Retention & Label Minimization Verification (`REQ-NCA-P3-05`)
- **Method:** Queried `/etc/loki/loki-config.yaml`, `systemd` services, and `http://127.0.0.1:3100/loki/api/v1/labels` on `Monitoring-Server` (`i-06c35352cc368053c`) via SSM.
- **Actual Result:** **PASSED**
  - `loki`, `prometheus`, `grafana-server`: all `active`.
  - Loki retention active: `retention_enabled: true`, `delete_request_store: filesystem`, `retention_period: 720h`.
  - Indexed labels (`["action","actor_role","app","container","filename","namespace","pod","stream"]`): zero employee PII (`email`/`name`) indexed.

### TC-09: Per-Employee Portal Auth, Archive Isolation, Profile Edit & XFCE4/xRDP Workspace (`2027-01-02`)
- **Method:** Rolled out upgraded `hr-api` + `hr-frontend` onto `k3s` (`build-portal-images.yml` `47a92f5`), tested `/health`, `/api/system/status`, archived employee login block, employee creation with auto-generated password, `PUT` edit (Name + Email + Role), employee self-service sign-in & password change, and `Run Live` provisioning of an **XFCE4 + xRDP** Ubuntu 24.04 workspace (`ws-sara-vandijk`, `i-0c0315d6e82ffa199`).
- **Actual Result:** **PASSED**
  - `GET /health`: `{"status":"ok","database":"connected","db_latency_ms":5.8,"api_pod":"hr-api-5cd8c6bf68-5kmqb","auth_mode":"HMAC-SHA256 Bearer"}`.
  - `GET /api/system/status`: reported `directory_counts: {"active": 0, "archived": 6, "total": 6}` and `lifecycle_runner: "running (i-052512f39d2e5890d)"`.
  - Archived login block (`daan.bakker@innovatech.nl`): **`HTTP 403`** (`{"error":"Account is offboarded or archived; portal access revoked"}`).
  - Smart Archive Duplicate & Rehire flow: re-adding `daan.bakker@innovatech.nl` returned **`HTTP 409`** (`Employee daan.bakker@innovatech.nl already exists in Archive. You can rehire them by opening the Archive tab and clicking Rehire next to their record.`); calling `POST /api/employees/6/rehire` on archived `test.hr@innovatech.nl` reactivated `status = 'nieuw'`, issued a fresh `temporary_password`, allowed employee Portal login, produced `4` clean `Dry Run` IAM/Workspace actions, and re-offboarded cleanly back to `uit_dienst`.
  - Employee lifecycle UI/API: created `Sara Klaassen` (returned unique `temporary_password`), updated Name/Email/Role to `Sara Van Dijk` (`sara.vandijk@innovatech.nl`, `software-engineer`), signed in as `employee` (saw own record only), updated password via `POST /api/auth/change-password`, and re-authenticated with new password.
  - **Live XFCE4 + xRDP Desktop (`i-0c0315d6e82ffa199` via SSM):** marker `{"employee": "sara-vandijk", "role": "software-engineer", "baseline": "hardened", "desktop": "xfce4-xrdp-ssm", "status": "ready"}`, `xrdp` = `active` (`LISTEN *:3389`), `.xsession` = `xfce4-session`, `ufw` = `Status: active`, `sshd` hardened (`permitrootlogin no`, `passwordauthentication no`), and `git`, `docker`, `code`, `xfce4-session`, `xfce4-terminal` verified installed.

### TC-10: Glass & Slate Vertical UI, Domain Lock, Confirmation Modals & AWS SES Welcome Email (`2027-01-02`)
- **Method:** Rolled out `hr-api` + `hr-frontend` (`fa36aaa` / `15e86fb`), verified DOM ID consistency (`73` used IDs, `0` missing), verified `k3s_ses_send_email` IAM policy (`IaC/03-security.tf`) and `/innovatech/cs3/ses_from_email` secret injection (`deploy-portal.yml`), and executed `Dry Run` + `Run Live` welcome email delivery tests alongside DNS/DMARC verification (`dig TXT _dmarc.student.fontys.nl`).
- **Actual Result:** **PASSED WITH REAL-WORLD DMARC FINDING**
  - **UI Hardening:** Vertical two-column layout renders cleanly; `@innovatech.nl` domain suffix lock + `type="text"` isolates browser autofill from `Work Email`; native browser `confirm()` dialogs replaced by `#offboardModal` and `#rehireConfirmModal`; `#syncResults` auto-hides after `30s` with manual `Close` button.
  - **AWS SES Sandbox & Error Isolation:** Before verifying the recipient in `eu-central-1`, `Run Live` returned `WELCOME_EMAIL_FAILED` (`MessageRejected: Email address is not verified in EU-CENTRAL-1`) cleanly without interrupting IAM/Workspace SSM dispatch. After identity verification, AWS SES accepted `SendEmail` (`WELCOME_EMAIL_SENT`).
  - **Anti-Spoofing / DMARC Diagnosis (`dig`):** Verified `_dmarc.student.fontys.nl` enforces `v=DMARC1; p=reject; pct=100` alongside SPF `-all`, causing Gmail receivers to reject unauthenticated AWS SES relays for `@student.fontys.nl`. Switched `/innovatech/cs3/ses_from_email` to a `p=none` sandbox identity for lab validation and documented custom domain DKIM/SPF/DMARC as the production control.

### TC-11: Code-Audit Security & Lifecycle Remediation (`2027-01-02`)
- **Method:** Audited `Scripts/lifecycle.py`, `Portal/api/app.py`, and `IaC/03-security.tf` and verified fixes via Python unit/integration simulation (`--mode local`, RFC glibc `$6$` test vector, and DOM/syntax checks):
  1. **Unified Per-Employee Password & Secret Isolation:** Removed `DB_PASSWORD` fallback from `TerraformWorkspaceManager`; each employee now uses **one personal password** across both the HR Portal and Ubuntu XFCE4/xRDP Desktop (`Username: <slug>`), stored strictly as one-way hashes in RDS (`password_hash` PBKDF2 + `linux_password_hash` glibc `$6$` SHA-512 shadow crypt verified against the official RFC `$6$saltstring$...` test vector, zero plaintext stored anywhere) and synchronized live to running workspaces via SSM on password change/reset.
  2. **Stale IAM & Workspace Cleanup on Email Rename:** Added `provisioned_email` and `pending_cleanup_emails` tracking across `Portal/api/app.py` (`PUT /api/employees/<id>`) and `Scripts/lifecycle.py`; verified end-to-end in local simulation that renaming an active employee queues `DRY_RUN:CLEANUP_STALE_IAM_USER` + `DRY_RUN:CLEANUP_STALE_WORKSPACE` and deletes the old IAM user + workspace on live execution (`pending_cleanup_emails -> NULL`) before provisioning the new identity.
  3. **30-Day GDPR Hard-Deletion Permission:** Added `iam:DeleteLoginProfile` (scoped to `arn:aws:iam::*:user/innovatech/*`) to both `github-runner-least-privilege` and `cs3-k3s-lifecycle-iam` in `IaC/03-security.tf`, plus `ssm:PutParameter`/`ssm:DeleteParameter` scoped to `/innovatech/cs3/workspaces/*`. *(Note: IAM policy updates in `IaC/03-security.tf` were verified in HCL and require targeted `terraform apply` on AWS before live 30-day IAM deletion runs.)*

### TC-12: Full Stack Hardening Verification Suite (`2027-01-02`)
- **Method:** Executed automated Python verification across `Portal/api/app.py`, `Portal/frontend/index.html`, `Scripts/lifecycle.py`, `Portal/k8s/01-api.yaml`, `IaC/03-security.tf`, `IaC/monitoring_setup.sh`, and `.github/workflows/*.yml`.
- **Actual Result:** **PASSED (`ALL_HARDENING_CHECKS_PASSED`)**
  - **UI XSS / Unicode Fixes:** Verified numeric-ID `onclick` lookups (`openOffboardModal(${Number(emp.id)})`, preventing apostrophe syntax breaks/XSS on names like `O'Brien`) and NFD diacritic stripping (`"Zoë Müller" -> "zoe.muller"`).
  - **Auth, Session & Probe Hardening:** Verified `/livez` liveness separation, `/api/auth/login` rate limiter (`429` after `10` attempts / `5 min`), individual `hr-specialist` `hr-admin` logins, immediate DB-backed Bearer revocation on offboarding, `409` concurrency guard on `Run Live`, and SES retry eligibility (`status IN ('nieuw', 'actief')`).
  - **Lifecycle Engine Resilience & GDPR Erasure (`--mode local`):** Verified `fcntl.flock` concurrency serialization, per-employee exception isolation (`EMPLOYEE_RECONCILE_ERROR` without aborting subsequent employees), active Mover workspace role re-provisioning (`REPROVISION_WORKSPACE_ROLE_CHANGE`), RDS `$6$` `linux_password_hash` consumption (with one-time random fallback for legacy rows and zero `DB_PASSWORD` reuse), SSM workspace baseline verification (`wait_until_hardened()` checking `/var/lib/innovatech-workspace-ready.json`, `ufw`, and `xrdp` before transitioning `nieuw -> actief`), and 30-day GDPR RDS PII anonymization (`HARD_OFFBOARD_ANONYMIZE_RDS`, clearing `password_hash` and `linux_password_hash`) plus Loki push integration (`LOKI_PUSH_URL`).
  - **IaC / CI/CD / Monitoring:** Verified `Scripts/**` image rebuild trigger, `240s` SSM deploy polling loop, Prometheus `HRPortalAPIDown` + `K3sClusterNodesMissing` alerts, narrowed `ec2:CreateTags` / `ssm:SendCommand` IAM conditions, and `ino-all-employees-workspace-ssm` ABAC `ssm:StartSession` (`EmployeeEmail == ${aws:username}`) policy in `IaC/03-security.tf`.

---

## 3. Remaining Test Scope (Optional / Future Production)

- **GitHub Actions `workflow_dispatch` Artifact Run (Optional):** Trigger `.github/workflows/loadtest-k6.yml` via GitHub Actions UI to archive downloadable JSON summary artifacts alongside the live SSM `k6` outputs already recorded in `TC-01` and `TC-02`.
- **RDS Reboot / Multi-AZ Failover Drill:** Out of scope for single-AZ `db.t3.micro` lab budget; recommended for production Multi-AZ deployment (`DEL-19`).

---

## What Follows Next

Having proven performance and pod self-healing here, `DEL-15` validates that the same platform actively blocks unauthorized lateral movement and enforces least-privilege RBAC, while `DEL-19` turns the `300`-VU bottleneck data into concrete optimization advice.
