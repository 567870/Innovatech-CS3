# Architecture Decisions & Unified Solution Story — Innovatech CS3

**Project:** Innovatech-CS3 (`CS3-MA-NCA`) — Automated Employee Lifecycle & HR Self-Service Platform  
**Reference Scenario:** Sendcloud, Eindhoven (~650 employees, 15–20% YoY growth, EU-distributed workforce)  
**Single Source of Truth:** Verified against live `IaC/`, `Scripts/`, `Portal/`, and `.github/workflows/`  
**Last Updated:** 2027-01-01  

---

## 1. The Solution Story: Why Every Piece Exists

Innovatech Solutions is scaling rapidly across Europe, and manual IT onboarding/offboarding (3–5 day delays, inconsistent tool access, and orphan accounts) creates both operational bottlenecks and GDPR compliance risks. Rather than building disconnected scripts, the solution was engineered as **one closed-loop system** across four logical stages:

1. **Foundation (`Phase 1` — `DEL-01` to `DEL-03`):** Before deploying any application or user account, we built a segmented Multi-AZ AWS VPC (`10.0.0.0/16`) with Zero-SSH administration (AWS SSM only), private Route 53 DNS (`innovatech.internal`), a Multi-AZ `k3s` cluster, an encrypted RDS MySQL database in isolated private subnets, and Day-1 cost governance (`$25`/month budget + resource tags).
2. **Automated Identity & Workspaces (`Phase 2` — `DEL-04` to `DEL-08`):** On top of that foundation, we defined group-based RBAC (`ino-*` AWS IAM groups), wrote an idempotent Python lifecycle engine (`Scripts/lifecycle.py`) using the RDS `employees` table as the single source of truth, and automated role-hardened Ubuntu 24.04 digital workspaces (`Scripts/workspaces/`) so a Developer receives Git/Docker/VS Code while HR receives LibreOffice/Chromium — never cross-contaminating tools.
3. **Self-Service Portal, Observability & Baseline Performance (`Phase 3` — `DEL-09` to `DEL-13`):** To eliminate manual DB edits, we deployed a containerized 3-tier HR Self-Service Portal (`hr-frontend` Nginx + `hr-api` Flask) on `k3s` behind `main-alb`, enforced `default-deny-all` Kubernetes NetworkPolicies, shipped structured UTC JSON audit logs via Promtail to Loki (`720h` GDPR retention), exposed internal-only `/metrics` on `:30081`, and validated `50`-VU baseline performance with `k6` (`p(95) = 22.07ms`, `0.00%` errors).
4. **Resilience, Security Proof, Cost & Advisory (`Phase 4` — `DEL-14` to `DEL-20`):** Finally, we stress-tested the platform to its `300`-VU breaking point (`p(95) = 1.47s`, HPA `6/6` @ `137%` CPU), proved zero-downtime pod recovery (`18s`), proved live `NetworkPolicy` lateral-movement blocking and RBAC denial, analyzed real 30-day AWS Cost Explorer data (`$57.80`), and translated those measurements into concrete optimization advice.

---

## 2. CS2 → CS3 Scope Transition (Why On-Premise Was Retired)

In Case Study 2 (CS2), the infrastructure included an on-premise component connected to AWS. In Case Study 3 (CS3), the on-premise component was **intentionally retired** for three documented reasons:
1. **Business Alignment (Sendcloud Scenario):** Sendcloud operates a cloud-first SaaS platform with remote EU teams; maintaining local on-premise AD/file servers introduces physical single points of failure and VPN bottlenecks for remote employees.
2. **Replacement by Cloud-Native Controls:** The on-premise management role is replaced in CS3 by **AWS Private Subnets + AWS SSM Session Manager (Zero-SSH)**, **EC2-hosted `k3s`**, and **automated Ubuntu 24.04 EC2 workspaces** — delivering identical enterprise segmentation without physical hardware overhead.
3. **Production Caveat:** If Innovatech retained legacy on-premise ERP/HR systems, a **Site-to-Site VPN or AWS Direct Connect** from `private_mgmt` (`10.0.20.0/24`) would be re-introduced.

---

## 3. Single Source of Truth — Naming, Topology & Terminology

All diagrams, tables, and deliverables must use these **exact** resource names and terms:

| Component | Exact Name / ID | Subnet Tier & CIDR | Important Terminology Rule |
| :--- | :--- | :--- | :--- |
| **Public Load Balancer** | `main-alb` | `public_1a` (`10.0.1.0/24`), `public_1b` (`10.0.2.0/24`) | Terminates HTTP `:80` (TLS `:443` pending ACM cert) |
| **`k3s` Control Plane** | `k3s-Server` | `private_web_1a` (`10.0.10.0/24`) | Private IP only; managed via SSM |
| **`k3s` Worker Nodes** | `k3s-Agent-1a`, `k3s-Agent-1b` | `private_web_1a` (`10.0.10.0/24`), `private_web_1b` (`10.0.11.0/24`) | Multi-AZ worker pool receiving ALB `30080` traffic |
| **Observability Host** | `Monitoring-Server` | `private_mgmt` (`10.0.20.0/24`) | Runs Prometheus, Grafana, Loki (`720h`), Node Exporter |
| **CI/CD Runner** | `GitHub-Self-Hosted-Runner` | `private_mgmt` (`10.0.20.0/24`) | Zero inbound ports (`runner_sg`); deploys via AWS SSM |
| **Employee Database** | `main-mysql-db` (`db.innovatech.internal`) | `private_db_1a` (`10.0.30.0/24`), `private_db_1b` (`10.0.31.0/24`) | **Isolated Private Subnet** *(NOT "air-gapped", because `k3s` nodes and the runner reach port `3306` via `db_sg` and `allow-api` NetworkPolicy)* |

### 3.1 Unified Cloud & `k3s` Architecture Diagram

```mermaid
flowchart TB
    User["HR Admin / Employee Browser"] -->|HTTP :80| ALB["main-alb (Public 10.0.1.0/24 & 10.0.2.0/24)"]

    subgraph VPC["AWS VPC 10.0.0.0/16 (eu-central-1)"]
        ALB -->|NodePort :30080| Agents["k3s-Agent-1a (10.0.10.0/24) & k3s-Agent-1b (10.0.11.0/24)"]
        Master["k3s-Server Control Plane (10.0.10.0/24)"] <-->|6443 / 8472 VXLAN| Agents

        subgraph K8s["k3s hr-portal Namespace (default-deny-all NetworkPolicy)"]
            FE["hr-frontend (Nginx :8080 public / :8081 metrics)"] -->|ClusterIP :5000| API["hr-api (Flask/Gunicorn, HPA 2-6 pods)"]
        end
        Agents --- K8s

        API -->|TCP :3306 via allow-api| RDS[("main-mysql-db RDS MySQL 8.0\nIsolated Private DB Subnets\n10.0.30.0/24 & 10.0.31.0/24")]

        subgraph Mgmt["Private Management Subnet (10.0.20.0/24)"]
            Mon["Monitoring-Server\nPrometheus / Grafana / Loki (720h)"]
            Runner["GitHub-Self-Hosted-Runner\nCI/CD + k6 Load Tests"]
        end

        Mon -->|Scrape :30081/metrics & :9100| Agents
        K8s -->|Promtail DaemonSet -> :3100| Mon
        Runner -->|AWS SSM Deploy| Master
        Runner -->|HTTP :80 Load Test| ALB
    end
```

### 3.2 End-to-End Employee Lifecycle Process Diagram

```mermaid
flowchart LR
    HR["HR Admin in Portal UI"] -->|POST /api/employees| API["hr-api (Flask)"]
    API -->|INSERT status='nieuw'| DB[("RDS MySQL employees")]
    DB -->|Read single source of truth| Engine["Scripts/lifecycle.py"]

    Engine -->|status='nieuw'| Joiner["Joiner: Create IAM User + Add ino-* Groups\nProvision Ubuntu Workspace (Ansible Role Apps)\nUpdate DB -> 'actief'"]
    Engine -->|status='actief' + role changed| Mover["Mover: Reconcile IAM Groups\n(Add new, remove old)"]
    Engine -->|status='vertrekt'| Soft["Soft Leaver: Strip IAM Groups & Keys\nDestroy Workspace EC2\nUpdate DB -> 'uit_dienst' + offboarded_at"]
    Soft -->|After >= 30 days GDPR retention| Hard["Hard Leaver: Delete IAM User Completely"]
```

---

## 4. Architecture Decision Records (ADRs & Comparison Criteria)

Every technical choice was evaluated against five explicit **Comparison Criteria**:
1. **Cost / FinOps (`REQ-NCA-P3-12`)** — Fits `$25`/mo lab budget & pay-per-use efficiency.
2. **Lab & SCP Constraints** — Works within Fontys AWS Academy / SSO Service Control Policies.
3. **Security & Zero Trust (`REQ-NCA-P3-06/07/09`)** — Supports least privilege and segmentation.
4. **Operational Simplicity** — Maintainable and rebuildable in `< 10` minutes.
5. **Scalability & Interoperability (`REQ-NCA-P3-01/11`)** — Supports automated scaling and standard protocols.

| ADR | Decision | Alternatives Considered | Comparison Criteria & Why Chosen | Honest Trade-Offs / Production Path |
| :--- | :--- | :--- | :--- | :--- |
| **ADR-01** | **AWS (`eu-central-1`)** | Azure, GCP, On-Premise | Extends CS1/CS2 foundation; `eu-central-1` (Frankfurt) guarantees EU GDPR data residency; native SSM removes SSH bastion costs. | Higher idle cost (`$57.80`/30d) if left running; mitigated via 100% destroy/rebuild scripts. |
| **ADR-02** | **`k3s` on Multi-AZ EC2** | Amazon EKS, Docker Swarm | Saves `~$73/month` EKS control-plane fee while providing full Kubernetes API, HPA, RBAC, and `NetworkPolicy` enforcement. | Self-managed control plane (`k3s-Server`); production at 650+ staff should evaluate EKS. |
| **ADR-03** | **AWS IAM Groups (`ino-*` for 6 company roles) + Signed Portal Bearer Tokens** | AWS IAM Identity Center (SSO), Keycloak OIDC | Fontys SCP blocks AWS IAM Identity Center creation; IAM Groups enforce least-privilege RBAC across 6 company roles (`software-engineer`, `platform-engineer`, `hr-specialist`, `customer-support`, `finance-ops`, `security-analyst`). Portal uses `POST /api/auth/login` + signed `HMAC-SHA256` Bearer tokens (eliminating header spoofing). | Production target remains federated OIDC SSO (Keycloak/IAM Identity Center). |
| **ADR-04** | **Ubuntu 24.04 EC2 + XFCE4/xRDP + Ansible via SSM** | AWS WorkSpaces, EC2 Windows | Day-1 check showed AWS WorkSpaces/Windows blocked or too slow/costly; Linux EC2 + Ansible enforces UFW, SSH hardening, and strict role-app separation automatically while serving an XFCE desktop strictly over SSM port-forwarding (`localhost:3389`, zero inbound ports). | Lightweight XFCE Linux desktop rather than full Windows VDI. |
| **ADR-05** | **RDS MySQL 8.0 (`db.t3.micro`)** | DynamoDB, In-Cluster MySQL Pod | Relational schema enforces unique emails and structured employee states; managed RDS survives `k3s` cluster rebuilds. | `pymysql.connect()` per request became a bottleneck at `300` VUs (`p(95)=1.47s`); needs connection pooling / RDS Proxy. |
| **ADR-06** | **Promtail + Loki + Prometheus + Grafana (`t3.micro`)** | ELK / OpenSearch, AWS CloudWatch Logs | Loki indexes only labels (not full text), fitting on a single `t3.micro` with `$0` per-GB ingestion fees; off-cluster host survives `k3s` overload. | Local EBS chunks do not survive `Monitoring-Server` destroy; production should use S3 backend with 30-day lifecycle. |
| **ADR-07** | **`k6` + On-Demand GitHub Actions** | Locust, Apache JMeter | Lightweight Go binary runs cleanly on `t3.micro` runner, supports code-defined `p(95)` thresholds, and exports JSON summaries for CI artifacts. | Requires `responseCallback` for intentional negative RBAC (`403`) checks so `http_req_failed` stays accurate. |

---

## 5. Planning Steering Log (Evidence of Active Management)

| Checkpoint | Trigger / Issue Discovered | Steering Decision Taken | Outcome |
| :--- | :--- | :--- | :--- |
| **Week 2 (Phase 2)** | Live CS2 AWS environment could not be disrupted yet. | Built `--mode local` SQLite/mock adapters in `lifecycle.py` and offline `terraform validate` (`DEL-08`). | Verified 100% idempotency (`13` → `0` changes) safely before AWS cutover. |
| **Week 3 (`DEL-11`)** | Self-audit identified Loki lacked `720h` GDPR retention and `hr-api` `/metrics` was unscraped. | Added `compactor` + `720h` retention and isolated `/metrics` onto `:8081` / `30081` (`monitoring_sg` only). | `hr-api -> up` in Prometheus; public ALB `/metrics` confirmed blocked. |
| **Week 3 (`DEL-13`)** | Initial `k6` baseline reported `25.00%` failed requests due to intentional `403` RBAC test. | Added `responseCallback: http.expectedStatuses(403)` in `Loadtests/baseline.js` and re-ran live. | Clean `0.00%` error rate, `100%` checks, `p(95)=22.07ms`. |
| **MS3 Feedback** | Teacher flagged `"air-gapped"` misnomer, diagram/table mismatch, missing Proftaak/narrative glue, and portal auth question. | Created this unified story spine, fixed terminology across repo, captured exact `curl` deny output in `DEL-15`, and documented honest risks. | Portfolio aligned to one single source of truth ahead of oral defense. |
