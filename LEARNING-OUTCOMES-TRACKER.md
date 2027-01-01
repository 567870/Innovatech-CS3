# Learning Outcomes Traceability Matrix — Innovatech CS3 (MA-NCA, AD Track)

**Project:** Innovatech-CS3 (`CS3-MA-NCA`) — Automated Employee Lifecycle & HR Self-Service Platform  
**Reference Scenario:** Sendcloud, Eindhoven (EU remote teams, ~650 employees, GDPR-regulated)  
**Academic Track:** Fontys HBO-ICT MA-NCA — **Associate Degree (AD)** *(strictly AD criteria for LO5 and LO6; BSc criteria are not used)*  
**Specialization Track:** **Flavor A** — Infrastructure Performance Engineer  
**Last Updated:** 2027-01-01 (Baseline Audit — Step 1)

> **Document Governance Rule:**  
> Per student decision, individual deliverable files (`Deliverables/DEL-XX.docx`) do **not** contain inline Learning Outcome (`LO1`–`LO6`) tags or sections. This document is the **single dedicated reference** linking every deliverable (`DEL-01`–`DEL-20`) to its applicable official Learning Outcomes, evidence, feedback history, and remaining gaps.

> **Tracking Labels Note:**  
> Status labels used in this matrix (e.g., *Not yet demonstrated*, *Partially demonstrated*, *Supported by implementation but missing evidence*, *Supported by documentation but missing practical validation*, *Demonstrated with sufficient evidence for review*) are **internal tracking descriptions** only. They do **not** replace the official Fontys Development-oriented Feedback Scale.

---

## 1. Deliverable-to-Learning-Outcomes Mapping Table (`DEL-01` – `DEL-20`)

A single deliverable may support multiple Learning Outcomes, and a single Learning Outcome requires evidence across several deliverables.

| DEL ID | Deliverable Title | Repo / Plan Status | Linked LOs | How This Deliverable Demonstrates the Linked LOs | Verified Evidence / Artifacts | Remaining Gaps |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **DEL-01** | Analysis & Requirements Document (`v1.3`) | Documented (`.docx` in repo, Done in Excel) | `LO1`, `LO4`, `LO5` | Methodically analyzes business processes (manual vs. target JML), translates `REQ-NCA-P3-01`–`13` into measurable targets, identifies GDPR/licensing/cost constraints, and documents early feasibility decisions (e.g., Linux workspace fallback, Flavor A selection). | [DEL-01 Analysis & Requirements (v1.3).docx](Deliverables/DEL-01%20Analysis%20%26%20Requirements%20%28v1.3%29.docx) (3,116 words, 3 images, covers `REQ-01`–`13`) | Explicitly tie research methodology and ethical/intercultural/sustainability rationale for `LO5` (AD) in final advisory/portfolio review. |
| **DEL-02** | Architecture Design Document (Cloud, K8s, Zero Trust, IAM) | Documented (`.docx` in repo, Done in Excel) | `LO1`, `LO2`, `LO4`, `LO5` | Designs Multi-AZ VPC, `k3s` cluster, RDS MySQL persistence, Zero Trust micro-segmentation, IAM RBAC hierarchy, and justifies AWS IAM Groups over IAM Identity Center (Fontys SCP constraint) vs. Keycloak/OIDC production target. | [DEL-02 Architecture Design.docx](Deliverables/DEL-02%20Architecture%20Design.docx) (2,371 words, 4 images); `Deliverables/Diagrams/DEL-02-Cloud-Network-ZeroTrust.drawio.png` | Verify strict parity between design claims (HTTPS/TLS, OIDC) and actual MVP implementation (HTTP:80, prototype header auth) to avoid contradictions. |
| **DEL-03** | Initial IaC Scripts (Networking, K8s, DB, Cost Tags) | Implemented & Documented (`.docx` in repo, Done in Excel) | `LO1`, `LO2`, `LO3`, `LO4` | Provisions repeatable AWS VPC, subnets, Security Groups, Multi-AZ `k3s`, encrypted private RDS MySQL, Route 53 private DNS, cost-allocation tags, AWS Budget, CloudWatch recovery alarms, and SSM self-hosted runner via Terraform. | [DEL-03 Initial IaC Scripts.docx](Deliverables/DEL-03%20Initial%20IaC%20Scripts.docx) (1,364 words, 7 images); `IaC/00-providers.tf` – `11-budget.tf`, `IaC/runner_setup.sh` | Runner IAM role uses `AdministratorAccess` (least-privilege gap for `LO2`); ALB lacks HTTPS listener (`443`). |
| **DEL-04** | Configured Identity Provider (AWS IAM Groups & Policies) | Implemented & Documented (`.docx` in repo, Done in Excel) | `LO2`, `LO3`, `LO5` | Implements group-only RBAC (`ino-all-employees`, `ino-developers`, `ino-platform-admins`, `ino-hr`, `ino-support`) in Terraform with least-privilege group policies, avoiding inline user policies and documenting the Fontys SCP workaround. | [DEL-04 Configured Identity Provider.docx](Deliverables/DEL-04%20Configured%20Identity%20Provider.docx) (353 words, 6 images); `IaC/03-security.tf`; `DEL-04-IAM-RBAC-Hierarchy.drawio.png` | Report is brief (353 words) and omits `REQ-NCA-P3-10` mapping; denied-access verification evidence should be strengthened in `DEL-15`. |
| **DEL-05** | Onboarding/Offboarding Automation Scripts | Implemented & Documented (`.docx` in repo, Done in Excel) | `LO1`, `LO2`, `LO3`, `LO4` | Automates Joiner/Mover/Soft-Leaver/Hard-Leaver lifecycle reading RDS MySQL as single source of truth; enforces idempotency, `--dry-run`, 30-day GDPR retention, and UTC JSON audit logs (`audit.log`). | [DEL-05 Onboarding-Offboarding Automation Scripts.docx](Deliverables/DEL-05%20Onboarding-Offboarding%20Automation%20Scripts.docx) (619 words, 5 images); `Scripts/lifecycle.py`; `Scripts/role_matrix.json`; `DEL-05-Lifecycle-State-Machine.drawio.png` | Document does not explicitly cite `REQ-NCA-P3-01`; formal end-to-end Portal → DB → IAM → Workspace test cases scheduled for `DEL-14`. |
| **DEL-06** | Device Management Configuration (Digital Workspace + Baseline + Role Apps) | Implemented & Documented (`.docx` in repo, Done in Excel) | `LO2`, `LO3` | Automates Ubuntu 24.04 EC2 workspace provisioning and teardown via Terraform + cloud-init + Ansible with UFW, SSH hardening, `unattended-upgrades`, non-root users, and strict role-based application separation. | [DEL-06 Device Management.docx](Deliverables/DEL-06%20Device%20Management.docx) (585 words, 5 images); `Scripts/workspaces/`; `IaC/09-cicd-and-patching.tf`; `DEL-06-Workspace-Provisioning-Pipeline.drawio.png` | Formal practical verification of role-app isolation (e.g., Developer vs. HR) and endpoint hardening checks needed in `DEL-14` / `DEL-15`. |
| **DEL-07** | IAM Implementation Report | Documented (`.docx` in repo, Done in Excel) | `LO2`, `LO4`, `LO5` | Consolidates role matrix, IAM group policy design, soft vs. hard offboarding GDPR rationale, offline verification summary, and SCP justification. | [DEL-07 IAM Implementation Report.docx](Deliverables/DEL-07%20IAM%20Implementation%20Report.docx) (455 words, 5 images) | Brief report (455 words); expand coverage of `REQ-NCA-P3-01`/`10` and cross-reference live RBAC denied-access proofs in `DEL-15`. |
| **DEL-08** | Reflection on Planning & Progress (Week 2 Checkpoint) | Documented (`.docx` in repo, Done in Excel) | `LO5`, `LO6` | Documents Week 2 plan-vs-actual pivot (building `--mode local` adapters to protect live CS2 AWS), repository hygiene audit, transparent AI-assisted development disclosure, and awareness of the need to verify generated code. | [DEL-08 Reflection on Planning & Progress.docx](Deliverables/DEL-08%20Reflection%20on%20Planning%20%26%20Progress.docx) (635 words, 3 images) | Missing explicit long-term AD professional development goals, concrete action plan, and recorded teacher/peer feedback (Intervision 1/2). |
| **DEL-09** | Functional HR Self-Service Portal (MVP) + Dockerfiles | Implemented & Documented (`.docx` in repo, Done in Excel) | `LO1`, `LO2`, `LO3` | Builds a containerized 3-tier HR portal (non-root Nginx 1.27 reverse proxy + non-root Flask/PyMySQL API + RDS MySQL) with `/health`, `/metrics`, UTC JSON audit logs, and automated GHCR builds. | [DEL-09 Functional HR Self-Service Portal + Dockerfiles.docx](Deliverables/DEL-09%20Functional%20HR%20Self-Service%20Portal%20%2B%20Dockerfiles.docx) (597 words, 4 images); `Portal/api/`; `Portal/frontend/`; `.github/workflows/build-portal-images.yml` | Header-based `X-Portal-Role` auth is a prototype (spoofable without OIDC/JWT proxy); template date (`Nov 25, 2026`) should be reviewed if updated. |
| **DEL-10** | Kubernetes Orchestration Manifests | Implemented & Documented (`.docx` in repo, Done in Excel) | `LO1`, `LO2`, `LO3`, `LO4` | Defines namespaces, Deployments (requests/limits, probes, non-root `securityContext`), ClusterIP/NodePort Services, HPA (2–6 pods @ 75% CPU), `default-deny-all` NetworkPolicies, K8s RBAC (`dev-readonly-user`), and automated SSM CD deployment. | [DEL-10 Kubernetes Orchestration Manifests.docx](Deliverables/DEL-10%20Kubernetes%20Orchestration%20Manifests.docx) (586 words, 5 images); `Portal/k8s/00`–`05`; `.github/workflows/deploy-portal.yml` | `DEL-10` cites `REQ-09` but omits explicit links to `REQ-06`/`REQ-13`; template date is `Nov 25, 2026`; live NetworkPolicy deny tests pending in `DEL-15`. |
| **DEL-11** | Log Management Configuration Document | Implemented (partial) & Documented (`.docx` in repo, Done in Excel) | `LO1`, `LO2`, `LO4` | Documents Promtail DaemonSet → Private Route 53 → Loki 2.9.4 pipeline, CRI prefix stripping, GDPR label minimization (no PII in Loki labels), LogQL audit queries, and Loki vs. ELK justification. Honestly flags the missing `720h` retention gap. | [DEL-11 Log Management Configuration Document.docx](Deliverables/DEL-11%20Log%20Management%20Configuration%20Document.docx) (544 words, 5 images); `Portal/k8s/06-promtail.yaml`; `IaC/monitoring_setup.sh` | **Hardening gap:** `IaC/monitoring_setup.sh` still lacks `limits_config.retention_period: 720h` and `compactor` (scheduled in Step 2). Template date is `Nov 25, 2026`. |
| **DEL-12** | API Documentation | **Documented in Repo** (`DEL-12-API-Documentation.md`) | `LO1`, `LO3` | Specifies REST endpoints (`GET`/`POST`/`PUT`/`/offboard`, `/health`, `/metrics`), auth headers, request/response schemas, HTTP status codes, and honest prototype auth disclosure to enable reliable interoperability. | [DEL-12-API-Documentation.md](Deliverables/DEL-12-API-Documentation.md) | Optionally reconcile `In Progress` vs. `W3-D8-T3 Done` status in Excel tracker. |
| **DEL-13** | Flavor A: Automated Performance & Load Testing Suite + CI/CD Pipeline | **Live Baseline Verified** (`p(95)=22.07ms`, `0.00%` err) | `LO3`, `LO4`, `LO5` | Provides automated `k6` baseline (`50` VUs, `p(95)<500ms`, `<1%` errors) and stress ramp (`50`→`300` VUs) scripts, plus an on-demand GitHub Actions workflow (`workflow_dispatch`) exporting JSON summary artifacts. | `Loadtests/baseline.js`, `Loadtests/stress.js`, `Loadtests/README.md`, `.github/workflows/loadtest-k6.yml`; live `k6` baseline (`10790/10790` checks, `8632` reqs, `107.71 req/s`, HPA `2→5` pods, Prometheus `hr-api -> up`) | Trigger `loadtest-k6.yml` via `workflow_dispatch` for artifact capture and run `stress.js` in Phase 4 (`DEL-14`). |
| **DEL-14** | Test Plan & Results (Functional, Design for Failure, Load/Stress) | **Live Verified (Partial)** (`DEL-14-Test-Plan-and-Results.md`) | `LO1`, `LO2`, `LO3`, `LO4` | Documents live `k6` baseline (`p(95)=22.07ms`), `300`-VU stress breaking point (`p(95)=1.47s`, `0.27%` errors, HPA `6/6` @ `137%` CPU), and zero-downtime `hr-api` pod kill & recovery (`18s`). | [DEL-14-Test-Plan-and-Results.md](Deliverables/DEL-14-Test-Plan-and-Results.md) | E2E Portal → `lifecycle.py` → Workspace role-app test (`TC-05`) and `workflow_dispatch` CI artifact run. |
| **DEL-15** | Security Implementation Report (Endpoint & Micro-Segmentation) | **Live Verified (Partial)** (`DEL-15-Security-Implementation-Report.md`) | `LO2`, `LO4`, `LO5` | Proves live K8s `NetworkPolicy` lateral-movement block (`nettest-dev` → `hr-api:5000` denied), K8s RBAC `kubectl auth can-i` isolation, public `/metrics` isolation, and documents honest residual risks (prototype auth, runner IAM, HTTP ALB). | [DEL-15-Security-Implementation-Report.md](Deliverables/DEL-15-Security-Implementation-Report.md) | Capture live `ufw status` / SSH hardening output from a provisioned EC2 workspace. |
| **DEL-16** | Monitoring Dashboard Configuration & Alerts | **Complete** (`DEL-16` + Grafana JSON + live Prometheus rules) | `LO1`, `LO4` | Configures 4 Prometheus alert rules (`K3sNodeDown`, `HighNodeCPU`, `HighAPILatencyP95`, `HighAPIErrorRate`) verified live on `Monitoring-Server` plus an exportable 4-panel Grafana dashboard JSON. | [DEL-16-Monitoring-Dashboards-and-Alerts.md](Deliverables/DEL-16-Monitoring-Dashboards-and-Alerts.md), `Monitoring/innovatech-cs3-dashboard.json`, `IaC/monitoring_setup.sh` | Capture final Grafana UI screenshot after importing `innovatech-cs3-dashboard.json` if desired. |
| **DEL-17** | Final Cost Management & Licensing Report | **Complete** (`DEL-17` with live AWS Cost Explorer data) | `LO4`, `LO5` | Analyzes real 30-day AWS Cost Explorer spend (`$57.80` total: RDS `$27.81`, EC2 `$24.42`), compares Open Source vs. Pay-Per-Use licensing, evaluates `$25`/mo budget variance, and proposes Sendcloud scaling optimizations. | [DEL-17-Final-Cost-Management-and-Licensing-Report.md](Deliverables/DEL-17-Final-Cost-Management-and-Licensing-Report.md), `IaC/11-budget.tf` | None (ready for portfolio review). |
| **DEL-18** | Final Operational Documentation (Architecture, Runbooks, Security Guide) | **Complete** (`DEL-18`) | `LO1`, `LO2`, `LO4` | Consolidates verified architecture, storage justification (`REQ-13`), 3 operational runbooks (portal outage, `lifecycle.py` sync failure, FinOps destroy/rebuild), Zero-SSH access, and automated patching/retention. | [DEL-18-Final-Operational-Documentation.md](Deliverables/DEL-18-Final-Operational-Documentation.md) | None (ready for portfolio review). |
| **DEL-19** | Flavor A: Performance, Reliability & Scalability Advisory Report | **Complete** (`DEL-19` backed by live `k6` data) | `LO4`, `LO5` | Delivers evidence-based advisory backed by `50`-VU baseline (`p(95)=22.07ms`) and `300`-VU stress (`p(95)=1.47s`, HPA `6/6` @ `137%` CPU), recommending MySQL connection pooling/RDS Proxy, Gunicorn/CPU tuning, and ethical/intercultural/sustainability substantiation (`LO5` AD). | [DEL-19-Flavor-A-Performance-Advisory-Report.md](Deliverables/DEL-19-Flavor-A-Performance-Advisory-Report.md) | None (ready for portfolio review). |
| **DEL-20** | Individual Reflection, Exported Git Repository & Final Presentation | **Not Started** (Phase 4) | `LO5`, `LO6` | Will synthesize long-term AD leadership goals, action outcomes, feedback processing across Intervisions, personal contribution vs. AI assistance, clean secret-free Git export, and final defense presentation. | Partial base only (`DEL-08` interim reflection; Git repo active) | Collect feedback history, write final AD reflection, audit Git export for secrets, and prepare defense slides/demo. |

---

## 2. Central Learning Outcomes Traceability Matrix (`LO1` – `LO6`)

### LO1 — Enhanced Interoperability

| # | Field | Details |
| :--- | :--- | :--- |
| 1 | **Learning Outcome** | `LO1` — Enhanced Interoperability |
| 2 | **Official Description & Criteria** | *"After conducting methodical research, I am able to analyze requirements, provide advice, create a design, and implement the rollout for a sustainable infrastructure for a large SME organization based on applicable standards, taking into account various types of data, integrations, protocols, communication, and applications."* |
| 3 | **Project Requirements** | `REQ-NCA-P3-01`, `REQ-NCA-P3-04`, `REQ-NCA-P3-05`, `REQ-NCA-P3-06`, `REQ-NCA-P3-10`, `REQ-NCA-P3-13` |
| 4 | **Research Performed** | Platform/architecture analysis in `DEL-01` & `DEL-02` (AWS VPC, `k3s` vs. EKS, RDS MySQL vs. alternatives, Loki vs. ELK, Private Route 53 DNS). |
| 5 | **Design Decisions** | 3-tier decoupled web stack (ALB → NodePort `30080` → Nginx `:8080` → Flask `:5000` → RDS MySQL `:3306`); Private Route 53 namespace (`innovatech.internal`) replacing hardcoded IPs; shared `employees` schema connecting HR Portal and Python lifecycle engine; Promtail → Loki HTTP ingestion over internal DNS. |
| 6 | **Actual Implementation** | VPC/subnets/routing, Route 53 private zone, ALB + 3-node Multi-AZ `k3s` cluster, RDS MySQL 8.0, Flask/PyMySQL API + Nginx proxy, Promtail DaemonSet → Loki. Schema column mismatch between `Portal/api/app.py` and `Scripts/lifecycle.py` resolved in Step 1 (`VARCHAR(255)` / `VARCHAR(100)`). |
| 7 | **Relevant Source-Code Files** | `IaC/02-network.tf`, `IaC/04-dns.tf`, `IaC/05-database.tf`, `IaC/06-k3s-cluster.tf`, `Portal/api/app.py`, `Portal/frontend/nginx.conf`, `Portal/k8s/01-api.yaml`, `Portal/k8s/02-frontend.yaml`, `Portal/k8s/06-promtail.yaml`, `Scripts/lifecycle.py` |
| 8 | **Relevant DEL Documents** | `DEL-01`, `DEL-02`, `DEL-03`, `DEL-05`, `DEL-09`, `DEL-10`, `DEL-11`, `DEL-12` (pending), `DEL-14` (pending), `DEL-18` (pending) |
| 9 | **Tests and Validation** | Offline `lifecycle.py` dry-run & idempotency verified per `DEL-08`; `terraform validate` reported in `DEL-06`/`DEL-08`; `python3 -m py_compile` passed locally in Step 1; live `/health` & Promtail → Loki evidence captured in `DEL-11` (dated `2026-12-09`). Formal E2E API/DB integration suite not yet executed. |
| 10 | **Evidence Files, Screenshots, Logs, Diagrams** | `Deliverables/Diagrams/DEL-02-Cloud-Network-ZeroTrust.drawio.png`, `DEL-04-IAM-RBAC-Hierarchy.drawio.png`, `DEL-05-Lifecycle-State-Machine.drawio.png`, `DEL-06-Workspace-Provisioning-Pipeline.drawio.png`; embedded images in `DEL-03`, `DEL-09`, `DEL-10`, `DEL-11`. |
| 11 | **Feedback Received** | None recorded yet in repository *(awaiting student input from Intervision reviews)*. |
| 12 | **Improvements Made After Feedback** | Pending feedback input. |
| 13 | **Personal Contribution** | Set architectural direction, integrated CS2 AWS foundation into CS3, protected live CS2 environment via local adapter pivot (`DEL-08`), aligned schema contract between Portal and Lifecycle engine, and approved audit-driven fixes. *(AI-assisted coding transparently disclosed in `DEL-08`.)* |
| 14 | **Remaining Gaps** | (1) `DEL-12` API Documentation / OpenAPI spec missing from repo; (2) Prometheus does not yet scrape `hr-api` `/metrics` (and Nginx does not proxy `/metrics` internally); (3) Formal E2E Portal → DB → IAM → Workspace test evidence pending (`DEL-14`). |
| 15 | **Tracking Status & Next Actions** | **Tracking status:** *Supported by implementation but missing evidence* (partial API docs & telemetry integration). **Next actions:** Enable internal `hr-api` `/metrics` scraping (Step 2), export `DEL-12` OpenAPI/Markdown doc (Step 3), run E2E tests in `DEL-14`. |

---

### LO2 — Enhanced Securing

| # | Field | Details |
| :--- | :--- | :--- |
| 1 | **Learning Outcome** | `LO2` — Enhanced Securing |
| 2 | **Official Description & Criteria** | *"After conducting methodical research, I am able to analyze requirements, provide advice, create a design, and implement modern and traditional advanced security measures, including measures to increase business continuity, across all infrastructure domains based on the analyzed requirements of a large SME."* |
| 3 | **Project Requirements** | `REQ-NCA-P3-02`, `REQ-NCA-P3-03`, `REQ-NCA-P3-06`, `REQ-NCA-P3-07`, `REQ-NCA-P3-09`, `REQ-NCA-P3-10` |
| 4 | **Research Performed** | Threat & Zero Trust design research in `DEL-01` & `DEL-02`; evaluation of AWS IAM Identity Center vs. IAM Users/Groups under Fontys SCP; endpoint hardening research (`DEL-06`). |
| 5 | **Design Decisions** | Defense-in-depth segmentation (public/private-web/private-mgmt/private-db subnets + Security Groups + K8s `default-deny-all` NetworkPolicies); Zero-SSH administration (AWS SSM Session Manager only); non-root containers (`uid 10001` API, `uid 101` Nginx); group-only IAM RBAC; encrypted `gp3` EBS & RDS storage; CloudWatch EC2 auto-recovery alarms; SSM SecureString secret delivery. |
| 6 | **Actual Implementation** | Security Groups (`alb_sg`, `k3s_nodes_sg`, `db_sg`, `monitoring_sg`, `runner_sg`, `workspaces_sg`), least-privilege `cs3-k3s-read-db-password` IAM policy, IAM groups (`ino-*`), K8s `04-networkpolicies.yaml` & `05-rbac-dev.yaml`, non-root Dockerfiles & `securityContext`, Ansible endpoint hardening (`ufw`, SSH config, `unattended-upgrades`), weekly SSM OS patching, CloudWatch auto-recovery. |
| 7 | **Relevant Source-Code Files** | `IaC/03-security.tf`, `IaC/05-database.tf`, `IaC/06-k3s-cluster.tf`, `IaC/09-cicd-and-patching.tf`, `IaC/10-resilience.tf`, `Portal/api/Dockerfile`, `Portal/api/app.py`, `Portal/frontend/Dockerfile`, `Portal/k8s/01-api.yaml`, `Portal/k8s/02-frontend.yaml`, `Portal/k8s/04-networkpolicies.yaml`, `Portal/k8s/05-rbac-dev.yaml`, `Scripts/workspaces/ansible/workspace_baseline.yml` |
| 8 | **Relevant DEL Documents** | `DEL-02`, `DEL-03`, `DEL-04`, `DEL-06`, `DEL-07`, `DEL-09`, `DEL-10`, `DEL-11`, `DEL-14` (pending), `DEL-15` (pending) |
| 9 | **Tests and Validation** | Code/manifest configurations inspected in read-only audit. **Not yet executed:** live denied-traffic tests proving K8s NetworkPolicy blocks lateral movement, HTTP `403` RBAC test log collection, endpoint hardening audit output, and Design-for-Failure recovery drills (pod/node/DB). |
| 10 | **Evidence Files, Screenshots, Logs, Diagrams** | `DEL-02-Cloud-Network-ZeroTrust.drawio.png`, `DEL-04-IAM-RBAC-Hierarchy.drawio.png`; screenshots embedded in `DEL-04`, `DEL-06`, `DEL-07`, `DEL-10`. |
| 11 | **Feedback Received** | None recorded yet in repository *(awaiting student input)*. |
| 12 | **Improvements Made After Feedback** | Pending feedback input. |
| 13 | **Personal Contribution** | Defined Zero Trust & Zero-SSH constraints, enforced secret hygiene (`.gitignore` audit excluding `terraform.tfvars` & `audit.log` documented in `DEL-08`), maintained honest disclosure of prototype controls. |
| 14 | **Remaining Gaps** | (1) **Prototype Auth:** `app.py` trusts client-supplied `X-Portal-Role` header without signed OIDC/JWT token (must be mitigated or clearly framed as MVP limitation, never production-grade); (2) **Runner IAM:** `github-runner-role` attaches `AdministratorAccess`; (3) **Transport Encryption:** ALB listener is HTTP `:80` only despite SG allowing `:443`; (4) **Practical Proofs:** Denied-access, lateral-movement, endpoint-hardening, and failure-recovery tests missing (`DEL-14`/`DEL-15`); (5) **Security Group Egress:** Broad `0.0.0.0/0` egress on several SGs needs tightening or justification. |
| 15 | **Tracking Status & Next Actions** | **Tracking status:** *Supported by implementation but missing evidence* (real security/continuity test proofs and risk remediation required). **Next actions:** Execute denied-access & Design-for-Failure tests and honestly evaluate residual risks in `DEL-14` & `DEL-15`. |

---

### LO3 — Enhanced Automation

| # | Field | Details |
| :--- | :--- | :--- |
| 1 | **Learning Outcome** | `LO3` — Enhanced Automation |
| 2 | **Official Description & Criteria** | *"After conducting methodical research, I am able, based on applicable standards, to analyze the requirements of a large SME and orchestrate the deployment of infrastructure, applications, and business processes using coding, tooling, and version control."* |
| 3 | **Project Requirements** | `REQ-NCA-P3-01`, `REQ-NCA-P3-02`, `REQ-NCA-P3-03`, `REQ-NCA-P3-04`, `REQ-NCA-P3-09`, Flavor A (Task 1) |
| 4 | **Research Performed** | Tool selection across Terraform (IaC), Python (`boto3`/`pymysql`), Ansible (endpoint config), Docker (containers), `k3s` (orchestration), GitHub Actions (CI/CD), and `k6` (planned load testing). |
| 5 | **Design Decisions** | Idempotent reconciliation engine (`lifecycle.py`) with `--mode local`/`aws`, `--dry-run`, and UTC JSON audit log; Terraform + cloud-init + Ansible for zero-touch workspaces; self-hosted private GitHub Actions runner in VPC; SSM-based CD pulling DB secrets from SSM Parameter Store at deploy time; destroy/rebuild repeatability keeping permanent state in S3/GHCR/SSM. |
| 6 | **Actual Implementation** | Full Terraform stack (`IaC/` + `Scripts/workspaces/`), `Scripts/lifecycle.py`, `Scripts/workspaces/ansible/workspace_baseline.yml`, Dockerfiles, `k3s` manifests, `cs3-ci.yml` (fixed `actions/checkout@v7` → `v4` in Step 1), `build-portal-images.yml`, `deploy-portal.yml`, weekly SSM OS patching. |
| 7 | **Relevant Source-Code Files** | `IaC/*.tf`, `IaC/runner_setup.sh`, `Scripts/lifecycle.py`, `Scripts/role_matrix.json`, `Scripts/workspaces/*`, `Portal/api/Dockerfile`, `Portal/frontend/Dockerfile`, `Portal/k8s/*.yaml`, `.github/workflows/cs3-ci.yml`, `.github/workflows/build-portal-images.yml`, `.github/workflows/deploy-portal.yml` |
| 8 | **Relevant DEL Documents** | `DEL-03`, `DEL-04`, `DEL-05`, `DEL-06`, `DEL-09`, `DEL-10`, `DEL-13` (pending), `DEL-14` (pending), `DEL-20` (pending) |
| 9 | **Tests and Validation** | `cs3-ci.yml` YAML & `actions/checkout@v4` verified locally (Step 1); `python3 -m py_compile` passed for `Portal/api/app.py` and `Scripts/lifecycle.py` (Step 1); offline idempotency (`13` mutations → `0` on re-run) documented in `DEL-08`. Live GitHub Actions execution after the `v4` fix has not yet been triggered. |
| 10 | **Evidence Files, Screenshots, Logs, Diagrams** | Git commit history (`git log`, 14 commits on `main`); `DEL-05-Lifecycle-State-Machine.drawio.png`; `DEL-06-Workspace-Provisioning-Pipeline.drawio.png`; screenshots in `DEL-03`, `DEL-05`, `DEL-06`, `DEL-09`, `DEL-10`. |
| 11 | **Feedback Received** | None recorded yet in repository *(awaiting student input)*. |
| 12 | **Improvements Made After Feedback** | Pending feedback input. |
| 13 | **Personal Contribution** | Chose custom Python engine over starter kit, designed offline/local testing strategy, audited `.gitignore` & lockfiles (`DEL-08`), verified repeatability flow, and approved CI workflow fix. |
| 14 | **Remaining Gaps** | (1) Automated `k6` load testing suite & `.github/workflows/loadtest-k6.yml` (`DEL-13`) not yet built; (2) Earlier Git commit messages (e.g., `tf`, `Del upload`) are informal — use clear Conventional Commits going forward; (3) Live run of updated `cs3-ci.yml` not yet executed. |
| 15 | **Tracking Status & Next Actions** | **Tracking status:** *Partially demonstrated* (strong core automation; missing Flavor A pipeline & live CI re-verification). **Next actions:** Build `Loadtests/` + `loadtest-k6.yml` (`DEL-13`), trigger CI verification when approved. |

---

### LO4 — Manage & Control Enhanced

| # | Field | Details |
| :--- | :--- | :--- |
| 1 | **Learning Outcome** | `LO4` — Manage & Control Enhanced |
| 2 | **Official Description & Criteria** | *"After conducting methodical research, I am able to advise and design an architecture based on analyzed requirements of a large SME that considers management aspects and processes and complies with laws and regulations."* |
| 3 | **Project Requirements** | `REQ-NCA-P3-05`, `REQ-NCA-P3-08`, `REQ-NCA-P3-11`, `REQ-NCA-P3-12`, `REQ-NCA-P3-13`, Flavor A (Task 2) |
| 4 | **Research Performed** | GDPR retention & EU residency (`eu-central-1`), Loki vs. ELK resource/cost trade-off (`DEL-11`), FinOps tagging/budget design (`DEL-01`, `DEL-03`), pay-per-use baseline notes. |
| 5 | **Design Decisions** | Centralized off-cluster Monitoring Server (`t3.micro` + 1 GB swap) running Prometheus/Grafana/Loki; GDPR label minimization in Promtail (no PII in indexed labels); 30-day GDPR retention policy (`gdpr_retention_days: 30` in `role_matrix.json`); Day-1 cost tags (`Project`, `Environment`, `ManagedBy`) + `$25`/month AWS Budget alert at 80%; destroy/rebuild FinOps pattern. |
| 6 | **Actual Implementation** | `IaC/11-budget.tf`, `IaC/00-providers.tf` default tags, `IaC/07-monitoring.tf`, `IaC/monitoring_setup.sh`, `IaC/10-resilience.tf`, `Portal/k8s/06-promtail.yaml`, `Scripts/role_matrix.json` (`gdpr_retention_days: 30`). |
| 7 | **Relevant Source-Code Files** | `IaC/00-providers.tf`, `IaC/07-monitoring.tf`, `IaC/monitoring_setup.sh`, `IaC/10-resilience.tf`, `IaC/11-budget.tf`, `Portal/k8s/06-promtail.yaml`, `Scripts/role_matrix.json` |
| 8 | **Relevant DEL Documents** | `DEL-01`, `DEL-02`, `DEL-03`, `DEL-05`, `DEL-07`, `DEL-10`, `DEL-11`, `DEL-13`–`DEL-19` (pending) |
| 9 | **Tests and Validation** | Live Promtail → Loki ingestion screenshots documented in `DEL-11`. **Missing:** Loki retention enforcement verification, `hr-api` Prometheus metric scraping, exported Grafana dashboards/alerts, real AWS Cost Explorer report, and legal/GDPR evidence review. |
| 10 | **Evidence Files, Screenshots, Logs, Diagrams** | Screenshots in `DEL-11`; `IaC/11-budget.tf` & `IaC/monitoring_setup.sh` configs. |
| 11 | **Feedback Received** | None recorded yet in repository *(awaiting student input)*. |
| 12 | **Improvements Made After Feedback** | Pending feedback input. |
| 13 | **Personal Contribution** | Enforced FinOps cost discipline (`$25`/mo budget + destroy/rebuild), conducted self-audit documenting missing Loki `720h` retention in `DEL-11`, and prioritized EU region (`eu-central-1`) + GDPR data minimization. |
| 14 | **Remaining Gaps** | (1) `IaC/monitoring_setup.sh` missing Loki `retention_period: 720h` & `compactor`; (2) Prometheus does not scrape `hr-api` `/metrics`; (3) No Grafana dashboards JSON in repo (`DEL-16`); (4) No Cost Explorer / licensing report (`DEL-17`); (5) No final operational runbooks (`DEL-18`); (6) No Flavor A performance advisory (`DEL-19`). |
| 15 | **Tracking Status & Next Actions** | **Tracking status:** *Partially demonstrated* (major operational/governance deliverables scheduled for Phase 4). **Next actions:** Fix Loki `720h` retention + `hr-api` Prometheus scraping (Step 2), then build `DEL-16`–`DEL-19`. |

---

### LO5 — Professional Standard *(Associate Degree — AD)*

| # | Field | Details |
| :--- | :--- | :--- |
| 1 | **Learning Outcome** | `LO5` — Professional Standard (**AD Track**) |
| 2 | **Official Description & Criteria** | *"You take responsibility when solving an ICT issue. You define and carry out your research using relevant selected methodologies, and provide advice to your stakeholders even in complex and uncertain contexts. You substantiate and validate future-oriented choices by use of ethical, intercultural, and sustainable arguments."* |
| 3 | **Project Requirements** | Cross-cutting across `REQ-NCA-P3-01`–`13` and Flavor A (Task 1 & Task 2). |
| 4 | **Research Performed** | Requirements analysis (`DEL-01`), architectural trade-off evaluation (`DEL-02`), Fontys SCP constraint investigation (`DEL-04`/`DEL-07`), Loki vs. ELK comparison (`DEL-11`). Explicit research methodology labeling (e.g., DOT Framework strategies) is not yet formalized across docs. |
| 5 | **Design Decisions** | Justified compromises under real constraints: AWS IAM Groups vs. Identity Center (SCP block), hardened Linux EC2 workspaces vs. Windows/WorkSpaces, self-hosted Loki vs. ELK/CloudWatch, transparent AI disclosure (`DEL-08`). |
| 6 | **Actual Implementation** | Complete working MVP infrastructure & portal demonstrating ownership over technical limitations and honest self-audit (`DEL-11`, `DEL-08`). |
| 7 | **Relevant Source-Code Files** | Whole repository (`IaC/`, `Scripts/`, `Portal/`, `.github/workflows/`) |
| 8 | **Relevant DEL Documents** | `DEL-01`, `DEL-02`, `DEL-04`, `DEL-07`, `DEL-08`, `DEL-11`, `DEL-13` (pending), `DEL-15` (pending), `DEL-17` (pending), `DEL-19` (pending), `DEL-20` (pending) |
| 9 | **Tests and Validation** | Read-only project audit performed; honest separation of verified vs. unverified items established in `REQUIREMENTS-TRACKER.md` and `PROJECT_STATE.md`. |
| 10 | **Evidence Files, Screenshots, Logs, Diagrams** | `DEL-01`, `DEL-02`, `DEL-08` (AI disclosure & pivot rationale), `DEL-11` (honest hardening gap). |
| 11 | **Feedback Received** | None recorded yet in repository *(awaiting student input)*. |
| 12 | **Improvements Made After Feedback** | Pending feedback input. |
| 13 | **Personal Contribution** | Owned project direction, proactively surfaced risks & SCP blockers, disclosed AI usage transparently, insisted on understanding/defending technical work rather than blind copying. |
| 14 | **Remaining Gaps** | (1) Explicit research methodology justification needed (especially in `DEL-19`); (2) Explicit **ethical** (GDPR privacy, AI ethics/transparency), **intercultural** (EU multi-country Sendcloud remote teams, UTC audit logging, EU data residency), and **sustainable** (right-sizing, FinOps, destroy/rebuild compute efficiency) arguments must be written and substantiated with evidence; (3) Stakeholder advisory report (`DEL-19`) not yet written. |
| 15 | **Tracking Status & Next Actions** | **Tracking status:** *Partially demonstrated*. **Next actions:** Complete evidence-based Flavor A testing (`DEL-13`/`DEL-14`) and substantiate future-oriented advice with ethical, intercultural, and sustainability arguments in `DEL-19`. |

---

### LO6 — Personal Leadership *(Associate Degree — AD)*

| # | Field | Details |
| :--- | :--- | :--- |
| 1 | **Learning Outcome** | `LO6` — Personal Leadership (**AD Track**) |
| 2 | **Official Description & Criteria** | *"You independently formulate goals and actions that demonstrate leadership in your own long term development as an ICT professional. You show that you are capable of carrying out these actions and achieving your goals, adjusting them as necessary."* |
| 3 | **Project Requirements** | General Requirement: Planning, Regular Reflection, Individual Reflection (`DEL-08`, `DEL-20`). |
| 4 | **Research Performed** | Self-reflection on learning attitude and AI-assisted development risk in `DEL-08`. |
| 5 | **Design Decisions** | Deliberately slowed down to validate AI-generated outputs offline (`--dry-run`, idempotency checks, `.gitignore` audit) and instituted a mentored 6-step learning workflow so every technical choice can be explained and defended independently. |
| 6 | **Actual Implementation** | Interim reflection completed (`DEL-08`); mentoring/learning-check workflow adopted for remaining tasks. |
| 7 | **Relevant Source-Code Files** | `AGENTS.md`, `PROJECT_STATE.md`, `LEARNING-OUTCOMES-TRACKER.md` |
| 8 | **Relevant DEL Documents** | `DEL-08` (interim), `DEL-20` (pending final reflection) |
| 9 | **Tests and Validation** | Verification of personal understanding is conducted incrementally through learning-check questions after each task (Step 10 workflow). |
| 10 | **Evidence Files, Screenshots, Logs, Diagrams** | [DEL-08 Reflection on Planning & Progress.docx](Deliverables/DEL-08%20Reflection%20on%20Planning%20%26%20Progress.docx) |
| 11 | **Feedback Received** | None recorded yet in repository *(awaiting student input from Intervision 1/2/3)*. |
| 12 | **Improvements Made After Feedback** | Pending feedback input. |
| 13 | **Personal Contribution** | Recognized risk of moving fast with AI without deep understanding (`DEL-08`), explicitly requested structured mentoring & LO tracking separation to build independent competence. |
| 14 | **Remaining Gaps** | (1) Long-term personal ICT development goals (`SMART` / concrete actions) not yet formally recorded; (2) No evidence yet of Intervision feedback received, adjustments made, and resulting progression; (3) Final reflection (`DEL-20`) pending. |
| 15 | **Tracking Status & Next Actions** | **Tracking status:** *Partially demonstrated* (early stage). **Next actions:** Record 2–3 concrete long-term AD development goals, add Intervision feedback as received, and trace iteration progress through `DEL-20`. |

---

## 3. Development-Oriented Feedback Scale Log (Benchmarks)

> **Source Transparency Note:**  
> Official reference URLs (`beleidswiki.fhict.nl` and Fontys Canvas assessment page) are not directly accessible from this local workspace environment. Therefore, no official scale levels or coach evaluations are invented here. Please paste official benchmark feedback received from your semester coach/peers so we can maintain an authentic progression log.

| Benchmark | Assessment Focus | Coach Position (Official) | Supporting Evidence | Gaps / Weaknesses Identified | Feedback Received | Changes Made Because of Feedback | Results of Changes | Next Actions |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Intervision 1** | Exercise elaborations, attendance, attitude | *Pending student input* | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* | Provide notes/feedback from Intervision 1 |
| **Intervision 2** | Portfolio assessment | *Pending student input* | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* | Provide notes/feedback from Intervision 2 |
| **Intervision 3** | Portfolio assessment | *Pending student input* | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* | Provide notes/feedback from Intervision 3 |
| **Final Assessment** | Complete portfolio & defense | *Pending (end of project)* | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* | Complete `DEL-12`–`DEL-20` & defense preparation |
