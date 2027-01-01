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
- **Profile:** `25 → 50 VUs` over `80s` (`UI /`, `GET /health`, `GET /api/employees` as `hr-admin`, and negative RBAC check without auth headers expecting `403`)
- **Actual Result:** **PASSED (`exit code 0`)**
  - **Checks:** `100.00%` (`10,790 / 10,790` passed)
  - **Total HTTP Requests:** `8,632` (`107.71 req/s`, `2,158` iterations)
  - **Error Rate (`http_req_failed`):** `0.00%` (`0 / 8,632`; threshold `< 1%`)
  - **Latency (`http_req_duration`):** `avg = 12.29ms`, `p(90) = 16.68ms`, **`p(95) = 22.07ms`** (threshold `< 500ms`), `max = 289.55ms`
  - **Kubernetes HPA Behavior:** `hr-api-hpa` automatically scaled `hr-api` from `2` to `5` replicas (`MAXPODS = 6`) during/after baseline load.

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

### TC-04: Central Observability & Telemetry Verification (`REQ-NCA-P3-11`)
- **Method:** Queried Prometheus `/api/v1/targets` and `sum(hr_api_requests_total)` on `Monitoring-Server` (`i-06c35352cc368053c`) via AWS SSM.
- **Actual Result:** **PASSED**
  - All targets `up`: `hr-api -> up`, `k3s-nodes -> up` (3 nodes), `monitoring-node -> up`, `prometheus -> up`.
  - `sum(hr_api_requests_total)` incremented from `306` to `1070` during live testing.

---

## 3. Remaining Test Scope (Not Yet Executed)

- **E2E Portal → `lifecycle.py` → AWS IAM → Ubuntu Workspace (`REQ-NCA-P3-01`–`03`):** Formal live test case provisioning a test Developer & HR user via the Portal UI and verifying role-based software isolation (`App 1` vs. `App 2`) on provisioned EC2 workspaces is pending.
- **Node / RDS Failover Drill:** Pod-level self-healing is verified; full EC2 worker node stop/recovery and RDS reboot persistence drill remain to be recorded.
- **GitHub Actions `workflow_dispatch` Artifact Run:** `baseline.js` and `stress.js` were executed directly on the AWS runner via SSM; triggering `.github/workflows/loadtest-k6.yml` via GitHub Actions UI to archive downloadable artifacts is pending.

---

## What Follows Next

Having proven performance and pod self-healing here, `DEL-15` validates that the same platform actively blocks unauthorized lateral movement and enforces least-privilege RBAC, while `DEL-19` turns the `300`-VU bottleneck data into concrete optimization advice.
