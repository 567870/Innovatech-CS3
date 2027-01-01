# Innovatech CS3 — Flavor A Performance & Load Testing (`k6`)

Automated performance and stress test suite for the 3-tier HR Self-Service Portal (`DEL-13` / `DEL-14`).

## Scripts

- `baseline.js`: Simulates expected normal load (`50 VUs`) across `/`, `/health`, `GET /api/employees` (`hr-admin`), and RBAC negative check (`403`).
  - Pass criteria: `p(95) < 500ms`, `http_req_failed < 1%`, `checks > 99%`.
- `stress.js`: Ramps `50 → 100 → 200 → 300 VUs` to trigger `k3s` HPA (`2–6` pods @ `75%` CPU) and identify infrastructure bottlenecks (API CPU, RDS connections, or ALB latency).

## Local Usage

```bash
TARGET_URL="http://<main-alb-dns>" k6 run Loadtests/baseline.js
TARGET_URL="http://<main-alb-dns>" k6 run Loadtests/stress.js
```

## CI/CD Usage

Trigger **Innovatech CS3 - k6 Performance & Load Test** (`.github/workflows/loadtest-k6.yml`) via GitHub Actions `workflow_dispatch`.
