# DEL-19 — Flavor A: Performance, Reliability & Scalability Advisory Report

**Project:** Innovatech-CS3 (`CS3-MA-NCA`) — Flavor A: Infrastructure Performance Engineer  
**Reference Scenario:** Sendcloud, Eindhoven (~650 employees, 15–20% YoY growth, EU remote workforce)  
**Research Methodology:** Applied Engineering / DOT Framework (Field & Lab Testing via `k6` + Telemetry Analysis via Prometheus/Kubernetes HPA)  

---

## 1. Context & Evidence-Based Performance Summary

In `DEL-14`, we moved beyond functional testing to measure how the Innovatech HR Portal behaves under normal (`50` VUs) and extreme (`300` VUs) concurrent load. This final Flavor A advisory report connects those exact measurements to concrete architectural improvements, explaining *why* the bottleneck occurred and justifying future-oriented choices on ethical, intercultural, and sustainability grounds (full ADR comparison criteria are documented in `ARCHITECTURE-DECISIONS.md`).

| Metric | Baseline (`50` VUs, `80s`) | Stress (`300` VUs, `140s`) | Target SLA |
| :--- | :---: | :---: | :---: |
| **Total Requests / Throughput** | `8,632` (`107.71 req/s`) | `29,932` (`213.55 req/s`) | — |
| **p(95) Latency** | **`22.07ms`** (PASS) | **`1.47s`** (BREACH) | `< 500ms` |
| **Average Latency** | `12.29ms` | `367.75ms` | — |
| **Error Rate (`http_req_failed`)** | **`0.00%`** (PASS) | **`0.27%`** (`82` failed) | `< 1.00%` |
| **HPA Replicas & CPU** | `2 → 5` pods | **`6/6` pods @ `137%` CPU** | Max `6` pods |

### Bottleneck Diagnosis
Under `300`-VU stress, `http_req_waiting` accounted for `367.68ms` of the `367.75ms` average latency while `hr-api` saturated its `6`-pod HPA ceiling at `137%` CPU. This pinpoints two compounding bottlenecks:
1. **Per-Request Database Connection Overhead:** `Portal/api/app.py` executes `pymysql.connect()` on every HTTP request without connection pooling, forcing ~`213` MySQL TCP/auth handshakes per second.
2. **Compute & Worker Ceiling:** `hr-api` containers are capped at `300m` CPU with Gunicorn running `-w 1 --threads 4`, and HPA is capped at `maxReplicas: 6`.

---

## 2. Concrete Infrastructure Optimization Recommendations

1. **Implement MySQL Connection Pooling / AWS RDS Proxy (Priority 1 — High Impact):**
   - Replace per-request `pymysql.connect()` with a pooled client (`DBUtils.PooledDB` / `SQLAlchemy` pool) or **AWS RDS Proxy** in front of `main-mysql-db`. Expected impact: eliminates repeated TLS/TCP/auth handshakes, cutting `p(95)` wait time under `300` VUs back below `500ms`.
2. **Tune `hr-api` Compute & HPA Thresholds (Priority 2):**
   - Increase Gunicorn workers (`-w 2 --threads 4`), raise `hr-api` CPU limit from `300m` to `500m`, and raise `hr-api-hpa` `maxReplicas` from `6` to `10` (with `70%` target CPU utilization for earlier scale-out before saturation).
3. **Production Observability & Security Hardening (Priority 3):**
   - Deploy Prometheus Agent / Grafana Alloy inside `k3s` to scrape **every** `hr-api` pod individually (instead of round-robin via `NodePort 30081`), move Loki storage from local EBS to KMS-encrypted **S3 with 30-day lifecycle rules**, and place an **OIDC/ALB HTTPS `:443` proxy** in front of the portal.
4. **Eliminate Single-Replica CoreDNS SPOF Discovered During Node-Loss Testing (Priority 2 — High Availability):**
   - Live worker-node failure testing (`DEL-14` `TC-07`, stopping `k3s-Agent-1b`) proved that `k3s` defaults to a single `coredns` replica (`1/1`), causing transient `504`/`502` outages when `coredns` resides on the failed node. Scale `coredns` to `>= 2` replicas with cross-AZ `podAntiAffinity` and enable RDS Multi-AZ in production.

---

## 3. Substantiation: Ethical, Intercultural & Sustainability Perspectives

- **Ethical (Data Privacy & Transparency):** HR records and audit logs contain employee PII. Enforcing Promtail label minimization (excluding `email`/`name` from indexed Loki labels), `720h` automatic log deletion, and 30-day IAM hard-offboarding protects employee privacy under GDPR. All engineering improvements (such as replacing spoofable `X-Portal-Role` headers with signed Bearer tokens and scoping `github-runner-role` down from `AdministratorAccess` to `github-runner-least-privilege`) and remaining limitations (HTTP-only `:80` ALB and local token auth vs. enterprise OIDC/Keycloak) are disclosed transparently.
- **Intercultural (EU Distributed Workforce):** Sendcloud operates across multiple European countries and time zones. Hosting in `eu-central-1` (Frankfurt) ensures EU data residency, while standardizing all API/lifecycle audit timestamps in **UTC ISO-8601** (`2027-01-01T11:00:00Z`) prevents cross-timezone ambiguity during incident or compliance audits.
- **Sustainability (Green Cloud & FinOps):** Right-sizing `k3s` nodes (`t3.small`) and `Monitoring-Server` (`t3.micro`), enabling HPA scale-in (`minReplicas: 2`) when load drops, and using automated destroy/rebuild scripts avoid idle over-provisioned servers — lowering both carbon footprint and monthly cloud spend.

---

## Story Conclusion

> **[SCREENSHOT GUIDE — Paste Before Story Conclusion]:**
> - **`SS-12` & `SS-17`:** `k6` Baseline vs. Stress comparison output alongside Grafana dashboard showing CPU/latency spike during `300`-VU stress.

Together, `DEL-01` through `DEL-19` form one traceable lifecycle: requirements (`DEL-01`) drove a segmented cloud design (`DEL-02`–`DEL-03`), which enabled automated IAM/workspaces (`DEL-04`–`DEL-07`) and a containerized HR portal (`DEL-09`–`DEL-12`), all validated through live load, resilience, security, and cost evidence (`DEL-13`–`DEL-18`) culminating in this advisory.
