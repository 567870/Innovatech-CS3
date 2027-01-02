# DEL-16 — Monitoring Dashboard Configuration & Alerts

**Project:** Innovatech-CS3 (`CS3-MA-NCA`)  
**Stack:** Prometheus `v2.50.1`, Node Exporter `v1.7.0`, Grafana Loki `v2.9.4`, Grafana  
**Host:** `Monitoring-Server` (`10.0.20.235`, `monitoring.innovatech.internal`, `t3.micro` + 1 GB swap)  

---

## 1. Context, Architecture & Data Collection

During the `DEL-14` load tests and `DEL-15` security checks, we relied on live telemetry to observe HPA scaling and `/metrics` isolation. This document formalizes that observability stack on `Monitoring-Server` (`10.0.20.235`), explaining how infrastructure metrics, application metrics, and GDPR-compliant logs flow into unified Prometheus alert rules and Grafana dashboards.

1. **Infrastructure Telemetry:** Prometheus scrapes `localhost:9090`, `localhost:9100` (`monitoring-node`), and auto-discovers all running EC2 instances tagged `Component=k3s` via `ec2_sd_configs` (`k3s-nodes:9100`).
2. **Application Telemetry (`hr-api`):** Flask exposes `/metrics` (`hr_api_requests_total`, `hr_api_request_duration_seconds`). Nginx proxies `/metrics` **only** on internal port `:8081` (`NodePort 30081`), restricted by `k3s_nodes_sg` to `monitoring_sg`.
3. **Centralized Logging:** Promtail DaemonSet (`Portal/k8s/06-promtail.yaml`) ships pod logs to Loki `:3100`, and `Scripts/lifecycle.py` (`--mode aws`) pushes IAM/Workspace/GDPR audit events directly to `http://monitoring.innovatech.internal:3100/loki/api/v1/push` (`app="lifecycle-engine"`) with `720h` (30-day) GDPR retention and `compactor` enabled (`IaC/monitoring_setup.sh`).
4. **Access Control:** `monitoring_sg` permits ports `3000`, `3100`, `9090` strictly from `10.0.0.0/16`. Engineers access Grafana via AWS SSM port forwarding (`localhost:3000`).

---

## 2. Alerting Rules (`/etc/prometheus/alert_rules.yml`)

| Alert Name | PromQL Expression | For | Severity | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `K3sNodeDown` | `up{job="k3s-nodes"} == 0` | `30s` | `critical` | Detects unreachable `node_exporter` on running `k3s` nodes |
| `K3sClusterNodesMissing` | `count(up{job="k3s-nodes"} == 1) < 3` | `30s` | `critical` | Fires even if a stopped EC2 node drops out of `ec2_sd_configs` |
| `HRPortalAPIDown` | `up{job="hr-api"} == 0 or absent(up{job="hr-api"})` | `30s` | `critical` | Detects complete HR Portal API metrics outage |
| `HighNodeCPU` | `100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[2m])) * 100) > 80` | `2m` | `warning` | Warns before compute saturation |
| `HighAPILatencyP95` | `histogram_quantile(0.95, sum(rate(hr_api_request_duration_seconds_bucket[2m])) by (le)) > 0.5` | `1m` | `warning` | Flags breach of `500ms` p95 SLA |
| `HighAPIErrorRate` | `(sum(rate(hr_api_requests_total{status=~"5.."}[2m])) / clamp_min(sum(rate(hr_api_requests_total[2m])), 1)) > 0.01` | `1m` | `critical` | Flags `>1%` server-side `5xx` errors |

> **Lab Monitoring Scope Note:** Stat panels in Row 1 use `or vector(0)` intentionally so zero-error periods render cleanly instead of `"No data"`, paired with `HRPortalAPIDown` / `K3sClusterNodesMissing` to guarantee real outages still trigger alerts.

### 2b. Alert Delivery Status (Known Lab Gap: No Alertmanager / SNS)
Prometheus evaluates all 6 alert rules every `5s` (`Firing` / `Pending` states are visible in **Prometheus UI → Alerts** and captured in `SS-16-alerts.png`), **but automated external alert delivery (Alertmanager / AWS SNS / Slack) is not configured in this lab** because there is no corporate Slack/Teams webhook and AWS SES remains in Sandbox mode without a verified corporate domain. In Sendcloud production, Prometheus forwards firing alerts to **Alertmanager → Slack / PagerDuty / AWS SNS** (`eu-central-1`) with Slack channel routing by `severity`.

---

## 3. Grafana Dashboard Configuration

The exportable Grafana dashboard JSON is committed at `Monitoring/innovatech-cs3-dashboard.json` (`uid: innovatech-cs3-overview`) and is **auto-provisioned via Terraform cloud-init (`IaC/07-monitoring.tf` + `IaC/monitoring_setup.sh`)** into `/etc/grafana/provisioning/dashboards/dashboards.yaml` and `/var/lib/grafana/dashboards/innovatech-cs3-dashboard.json`, so every full `destroy` + `apply` rebuild loads all panels and Prometheus/Loki queries automatically without manual import. The dashboard is organized into an executive 4-row layout with units and SLA threshold lines:
- **Row 1 — Instant Health & SLA Stat Cards:** `k3s Nodes Ready` (`3/3`), `HR API Throughput` (`req/s`), `HR API p95 Latency` (color-coded against `< 500ms` SLA), and `5xx Error Rate` (color-coded against `< 1%`).
- **Row 2 — Application Performance Graphs:** `HR API Request Rate by HTTP Status` and `HR API p95 Latency vs. 500ms SLA` (with red SLA line + `last`/`mean`/`max` table legend).
- **Row 3 — Cluster Resource Graphs (`0–100%`):** `k3s Nodes CPU Utilization (%)` (with `80%` alert threshold line) and `k3s Nodes Memory Utilization (%)`.
- **Row 4 — GDPR Audit Trail:** `HR Portal Audit & Security Logs` (`Loki`, `{namespace="hr-portal", app="hr-api"} | json | action != ""`, filtering out gunicorn startup noise).

> **[SCREENSHOT GUIDE — Paste in Sections 2 & 3]:**
> - **`SS-11`:** Grafana → Explore → Loki showing parsed JSON audit logs (`action`, `actor_role` labels; no PII in labels).
> - **`SS-16`:** Prometheus (`http://localhost:9090` via SSM port-forward) → **Status → Targets** (all `UP`, including `hr-api` on `:30081`) and **Alerts** (showing all 4 rules).
> - **`SS-17`:** Grafana (`http://localhost:3000`) showing imported `Monitoring/innovatech-cs3-dashboard.json` panels (`Request Rate`, `p95 Latency`, `k3s Nodes CPU`, `Loki Logs`).

---

## What Follows Next

Observability tracks technical health, but sustainable operations also require financial visibility. `DEL-17` analyzes the real 30-day AWS Cost Explorer spend behind these exact resources.
