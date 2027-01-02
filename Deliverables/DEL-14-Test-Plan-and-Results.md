# DEL-14 — Test Plan & Verified Execution Results

**Project:** Innovatech-CS3 (`CS3-MA-NCA`) — Automated Employee Lifecycle & HR Self-Service Platform  
**Environment:** AWS `eu-central-1` (Frankfurt) — Multi-AZ `k3s` + RDS MySQL 8.0 (`db.t3.micro`) + `main-alb`  
**Date Executed:** 2027-01-01  

---

## 1. Context, Scope & Methodology

Following the API contract (`DEL-12`) and the automated `k6` pipeline setup (`DEL-13`), building an infrastructure is not enough — we must **prove** under real load and simulated failure that it meets Innovatech's requirements (`p(95) < 500ms`, `< 1%` error rate under normal baseline load, zero-downtime self-healing, and bottleneck identification under stress). The flow below summarizes how `k6` traffic exercises the `k3s` HPA and Prometheus telemetry during these tests:

```mermaid
flowchart LR
    K6["k6 on Private Runner"] -->|50 -> 300 VUs| ALB["main-alb"]
    ALB --> FE["hr-frontend (2 pods)"]
    FE --> API["hr-api (HPA: 2 -> 6 pods)"]
    API --> RDS[("main-mysql-db")]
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
- **Note:** `Loadtests/baseline.js` was subsequently updated to authenticate via `POST /api/auth/login` and verify `HTTP 401` on spoofed headers; a fresh post-auth `k6` CI artifact run via `loadtest-k6.yml` is recommended for archival.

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
> - **`SS-08`:** HR Portal UI showing `Dry Run` results table, active employees with real `i-...` Workspace IDs, and `Online` system badge.
> - **`SS-10`:** `kubectl get pods,svc,hpa,networkpolicy -n hr-portal -o wide` and EC2 Console showing `ws-...` workspace instance.

---

## 3. Remaining Test Scope (Not Yet Executed)

- **Workspace Cross-Role App Isolation (`App 1 vs. App 2` Login Test):** Verify via SSM/Ansible check on a `software-engineer` vs. `hr-specialist` workspace that `code`/`docker` exist only for engineers and `libreoffice` only for HR/finance.
- **Node / RDS Failover Drill:** Pod-level self-healing is verified; full EC2 worker node stop/recovery and RDS reboot persistence drill remain to be recorded.
- **GitHub Actions `workflow_dispatch` Artifact Run:** Trigger `.github/workflows/loadtest-k6.yml` via GitHub Actions UI to archive downloadable post-auth `k6` JSON artifacts.

---

## What Follows Next

Having proven performance and pod self-healing here, `DEL-15` validates that the same platform actively blocks unauthorized lateral movement and enforces least-privilege RBAC, while `DEL-19` turns the `300`-VU bottleneck data into concrete optimization advice.
