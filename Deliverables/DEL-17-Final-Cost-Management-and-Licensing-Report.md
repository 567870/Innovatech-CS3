# DEL-17 — Final Cost Management & Licensing Report

**Project:** Innovatech-CS3 (`CS3-MA-NCA`)  
**Region:** `eu-central-1` (Frankfurt)  
**Billing Data Source:** Live AWS Cost Explorer (`2026-12-02` to `2027-01-01`) & AWS Budgets (`cs3-innovatech-monthly-budget`)  

---

## 1. Context & Actual AWS Cost Breakdown (`2026-12-02` – `2027-01-01`)

Every architectural choice documented in `ARCHITECTURE-DECISIONS.md` (such as choosing `k3s` over EKS and self-hosted Loki over CloudWatch Logs) was driven by FinOps constraints. This report validates those decisions against **real 30-day AWS Cost Explorer billing data** (`UnblendedCost` grouped by `SERVICE`) and evaluates licensing implications at Sendcloud production scale:

| AWS Service | 30-Day Actual Spend (USD) | Share of Total | Primary Cost Driver |
| :--- | :---: | :---: | :--- |
| **Amazon RDS** | `$27.8098` | `48.1%` | `db.t3.micro` + `20` GB encrypted storage (running continuously across CS2/CS3) |
| **Amazon EC2 - Compute** | `$13.7167` | `23.7%` | `k3s-Server` (`t3.small`), `k3s-Agent-1a/1b` (`t3.small`), `Monitoring-Server` & `Runner` (`t3.micro`) |
| **EC2 - Other** | `$10.7007` | `18.5%` | NAT Gateway hourly/data processing + `gp3` EBS volumes |
| **Amazon Elastic Load Balancing** | `$2.8358` | `4.9%` | `main-alb` hourly + LCU charges |
| **Amazon Virtual Private Cloud** | `$2.1834` | `3.8%` | Public IPv4 / VPC networking charges |
| **Amazon Route 53** | `$0.5000` | `0.9%` | Private Hosted Zone (`innovatech.internal`) |
| **Amazon CloudWatch** | `$0.0485` | `0.1%` | EC2 Auto-Recovery metric alarms |
| **Amazon S3 / KMS / Secrets** | `$0.0036` | `<0.1%` | Terraform remote state & KMS encryption |
| **Total 30-Day Spend** | **`$57.80`** | **`100%`** | |

### Budget Governance Observation
- `IaC/11-budget.tf` enforces `cs3-innovatech-monthly-budget` with a **`$25.00 USD/month`** limit and an **80% actual-spend alert** (`$20.00`).
- **Real Finding:** The 30-day rolling total (`$57.80`) exceeded the `$25.00` lab budget primarily because RDS (`$27.81`) and always-on EC2/NAT resources accumulate continuous hourly charges. On `2027-01-01` (new billing month), `ForecastedSpend` is `$4.954 USD` (`HEALTHY`), and the **100% Destroy/Rebuild pattern** (`PROJECT_STATE.md`) is the primary FinOps control to keep lab costs within budget when not actively testing.

> **[SCREENSHOT GUIDE — `SS-18` (Paste Below Section 1)]:**
> - Capture **AWS Console → Billing & Cost Management → Cost Explorer** (30-day view grouped by Service) and **AWS Budgets (`cs3-innovatech-monthly-budget`)**.

---

## 2. Licensing & Pay-Per-Use Model Overview (`REQ-NCA-P3-08`)

| Layer | Chosen Technology | Licensing Model | Pay-Per-Use / Cost Implication |
| :--- | :--- | :--- | :--- |
| **Container Orchestration** | `k3s` on EC2 | Open Source (Apache 2.0) | `$0` control-plane fee (saves `~$73/mo` vs. Amazon EKS control plane); pay only for EC2 + EBS. |
| **Observability Stack** | Prometheus, Grafana, Loki, Promtail | Open Source (Apache 2.0 / AGPLv3) | `$0` per-GB ingestion license (unlike CloudWatch Logs or commercial SaaS); runs on a single `t3.micro`. |
| **Automation & CI/CD** | Terraform, Python, Ansible, GitHub Actions | Open Source / Free Tier (Self-hosted) | Self-hosted runner avoids GitHub-hosted private-repo minute overages; SSM Session Manager is free for standard EC2 management. |
| **Database** | AWS RDS MySQL 8.0 | Managed Cloud Pay-Per-Use (GPLv2 engine) | Billed hourly for compute + allocated GB/month; no commercial DB license fee (unlike SQL Server/Oracle). |
| **Welcome Email Delivery** | AWS SES (`eu-central-1`) | Cloud Pay-Per-Use (Shared IPs) | `$0` fixed monthly fee; `$0.10–$0.16` per `1,000` outbound emails + `$0.12/GB` transfer (`< $0.01` total for lab tests). |

---

## 3. 12-Month Scaling Projection for Sendcloud (~650 Employees)

At Sendcloud production scale (~650 employees, Multi-AZ HA, RDS Proxy, OIDC/Keycloak, and S3 Loki storage):
- **Recommended Optimization Levers:**
  1. **1-Year Compute Savings Plan / Reserved Instances** for baseline `k3s` nodes and RDS (`~30–40%` savings vs. On-Demand).
  2. **Schedule Non-Prod Environments:** Stop dev/staging EC2/workspaces outside office hours (08:00–18:00 Mon–Fri) for `~65%` compute reduction.
  3. **VPC Endpoints (S3/SSM)** in production to reduce NAT Gateway data-processing fees.
  4. **Verified Corporate Domain in AWS SES:** Verify a dedicated domain with Easy DKIM/SPF/DMARC (avoiding Dedicated IP fees unless high volume justifies `$24.95/IP/mo`).

---

## What Follows Next

Having verified cost governance here, `DEL-18` provides the day-to-day operational runbooks (including the FinOps Destroy/Rebuild procedure) needed to operate the platform reliably.
