# Copy-Paste Upgrade Guide for `DEL-01` – `DEL-11` (Story Coherence, Terminology & Diagrams)

**Purpose:** Use this guide to update your existing `DEL-01` – `DEL-11` Google Docs / Word files **without losing your existing screenshots or formatting**. It directly resolves the MS3 teacher feedback:
1. **Single Source of Truth:** Consistent resource names (`k3s-Server`, `k3s-Agent-1a`, `k3s-Agent-1b`, `Monitoring-Server`, `GitHub-Self-Hosted-Runner`, `main-alb`, `main-mysql-db`).
2. **Terminology Fix:** Remove `"air-gapped"` for RDS everywhere and replace it with **`"isolated private DB subnets"`** (since `k3s` pods reach RDS on port `3306`).
3. **CS2 → CS3 On-Premise Explanation:** Explicitly explain why the CS2 on-premise component was retired in CS3.
4. **Narrative Coherence (`Toegankelijkheid`):** Add an opening **"Why This Exists / Story Context"** and a closing **"What Follows Next"** around your tables so every deliverable reads as one connected story.
5. **Comparison Criteria (`LU5`):** State the 5 evaluation criteria (Cost, SCP/Lab Constraints, Security, Operational Simplicity, Scalability) whenever justifying choices.
6. **Zero inline LO tags:** Keep `DEL-01` – `DEL-11` free of `LO1`–`LO6` tags; all LO mappings remain in `LEARNING-OUTCOMES-TRACKER.md`.

---

## New Diagrams Ready to Paste (Replace Old Architecture / Lifecycle Diagrams)

1. **`Deliverables/Diagrams/CS3-Unified-Cloud-k3s-Architecture.png`** — Insert into **`DEL-02`** (and optionally `DEL-03` / `DEL-10`). Shows `k3s-Server` + `k3s-Agent-1a/1b`, all 4 subnet tiers, Security Groups, `hr-frontend` (`:8080` / `:8081`), `hr-api` (HPA `2-6`), `Monitoring-Server` (`:3100` Loki `720h`, `:30081`), `GitHub-Self-Hosted-Runner`, and **Isolated Private DB Subnets** (`10.0.30.0/24` & `10.0.31.0/24`).
2. **`Deliverables/Diagrams/CS3-Employee-Lifecycle-Process.png`** — Insert into **`DEL-01`**, **`DEL-05`**, and **`DEL-06`**. Replaces loose lifecycle tables with a clear end-to-end process diagram (HR Portal → RDS `employees` → `lifecycle.py` → Joiner / Mover / Soft Leaver / Hard Leaver).

---

## Per-Deliverable Copy-Paste Updates

### `DEL-01` — Analysis & Requirements (`v1.3`)
- **Action:** Insert `CS3-Employee-Lifecycle-Process.png` in the target onboarding/offboarding process section. Replace any `"air-gapped"` DB phrasing with `"isolated private DB subnets"`.
- **Paste at the start of the Comparison / Flavor section:**
  > *"Every architectural decision in this project is evaluated against five explicit criteria: (1) Cost & FinOps (`$25`/month lab budget), (2) Fontys AWS Academy / SCP constraints, (3) Zero Trust security & segmentation, (4) Operational simplicity (<10-minute rebuild), and (5) Scalability & standards-based interoperability."*
- **Paste at the end of `DEL-01`:**
  > *"With the business context (Sendcloud), measurable requirements (`REQ-NCA-P3-01`–`13`), and target lifecycle process defined, `DEL-02` translates these requirements into a segmented AWS VPC, Multi-AZ `k3s`, and Zero Trust architecture."*

---

### `DEL-02` — Architecture Design
- **Action:** **Replace** the old cloud diagram with **`CS3-Unified-Cloud-k3s-Architecture.png`**. Verify every table uses `k3s-Server`, `k3s-Agent-1a`, `k3s-Agent-1b`, `Monitoring-Server`, `GitHub-Self-Hosted-Runner`, `main-alb`, and `main-mysql-db`. Replace `"air-gapped"` with `"isolated private DB subnets"`.
- **Paste as a dedicated subsection (`CS2 to CS3 Scope Transition: Retiring On-Premise`):**
  > *"In Case Study 2 (CS2), Innovatech's architecture included an on-premise environment linked to AWS. In Case Study 3 (CS3), the on-premise component is intentionally retired to align with Sendcloud's cloud-first, EU-distributed remote workforce. Physical on-premise servers are replaced by AWS Private Subnets, Zero-SSH administration via AWS SSM Session Manager, Multi-AZ `k3s` workloads, and automated Ubuntu 24.04 EC2 digital workspaces. Should legacy on-premise systems be retained in production, a Site-to-Site VPN or AWS Direct Connect link from `private_mgmt` (`10.0.20.0/24`) would bridge the two environments."*
- **Paste at the end of `DEL-02`:**
  > *"Having established the cloud, network, and IAM architecture in `DEL-02`, `DEL-03` implements this design repeatably as Infrastructure as Code using Terraform."*

---

### `DEL-03` — Initial IaC Scripts
- **Action:** Replace any `"air-gapped"` wording with `"isolated private DB subnets"`.
- **Paste before the Terraform files table:**
  > *"Building directly on the four-tier VPC and Multi-AZ `k3s` topology designed in `DEL-02`, the Terraform modules in `IaC/` (`00-providers.tf` through `11-budget.tf`) codify the exact network, security groups, RDS database, `k3s` cluster, monitoring host, self-hosted runner, and monthly budget so the entire foundation can be destroyed and rebuilt identically."*
- **Paste at the end of `DEL-03`:**
  > *"With the AWS foundation, `k3s` cluster, and persistent RDS database live from `DEL-03`, Phase 2 (`DEL-04`–`DEL-06`) builds the Identity Provider, employee lifecycle automation, and managed digital workspaces on top of it."*

---

### `DEL-04` — Configured Identity Provider
- **Action:** Expand brief text (currently ~353 words) with clear narrative glue and explicit `REQ-NCA-P3-09` & `REQ-NCA-P3-10` context.
- **Paste at the start of `DEL-04`:**
  > *"Now that `DEL-03` has provisioned the core AWS infrastructure, users and services need controlled access. Because Fontys AWS Academy SCPs block AWS IAM Identity Center (SSO), we evaluated alternatives against our comparison criteria (SCP compatibility, least privilege, and zero inline user policies) and implemented group-based RBAC via AWS IAM Groups (`ino-all-employees`, `ino-developers`, `ino-platform-admins`, `ino-hr`, `ino-support`) in `IaC/03-security.tf`. In production, an OIDC IdP such as Keycloak or IAM Identity Center would federate these same role groups."*
- **Paste at the end of `DEL-04`:**
  > *"With the IAM role groups established in `DEL-04`, `DEL-05` automates assigning and revoking employee accounts across these groups based on the RDS `employees` table."*

---

### `DEL-05` — Onboarding-Offboarding Automation Scripts
- **Action:** Insert **`CS3-Employee-Lifecycle-Process.png`**. Explicitly reference `REQ-NCA-P3-01`.
- **Paste at the start of `DEL-05`:**
  > *"To satisfy `REQ-NCA-P3-01` without manual IT tickets, `Scripts/lifecycle.py` connects the RDS MySQL `employees` table (`DEL-03`) to the AWS IAM groups (`DEL-04`). As shown in the process diagram below, the script runs idempotently across four lifecycle states (Joiner, Mover, Soft Leaver, and 30-day GDPR Hard Leaver), supports `--dry-run`, and writes structured UTC JSON audit logs."*
- **Paste at the end of `DEL-05`:**
  > *"Account provisioning alone is not enough — new employees also need a hardened workstation with role-appropriate software. `DEL-06` extends `lifecycle.py` to automate digital workspace provisioning and teardown."*

---

### `DEL-06` — Device Management
- **Action:** Insert **`CS3-Employee-Lifecycle-Process.png`** (or reference the workspace branch of the lifecycle).
- **Paste at the start of `DEL-06`:**
  > *"Triggered automatically by `Scripts/lifecycle.py` (`DEL-05`), `Scripts/workspaces/` provisions a dedicated Ubuntu 24.04 EC2 workspace for each active employee (`REQ-NCA-P3-02`, `REQ-NCA-P3-03`). We selected Linux EC2 + Ansible via SSM over AWS WorkSpaces/Windows based on our comparison criteria (SCP availability, cost, and automated configuration repeatability). Every workspace enforces a mandatory security baseline (UFW, SSH hardening, `unattended-upgrades`, non-root user) before installing role-specific tools."*
- **Paste at the end of `DEL-06`:**
  > *"With IAM groups (`DEL-04`), lifecycle scripts (`DEL-05`), and role-hardened workspaces (`DEL-06`) implemented, `DEL-07` consolidates the end-to-end IAM verification and security review."*

---

### `DEL-07` — IAM Implementation Report
- **Action:** Expand brief text (~455 words) to connect `DEL-04`, `DEL-05`, and `DEL-06` and explicitly cover `REQ-NCA-P3-01`, `REQ-NCA-P3-09`, and `REQ-NCA-P3-10`.
- **Paste at the start of `DEL-07`:**
  > *"This report brings together the Identity Provider configuration (`DEL-04`), automated Joiner/Mover/Leaver engine (`DEL-05`), and role-based workspace provisioning (`DEL-06`) to verify that permissions flow consistently from the `role_matrix.json` policy definition to AWS IAM and endpoint devices."*
- **Paste at the end of `DEL-07`:**
  > *"Having completed Phase 2's identity and workspace automation, `DEL-08` reflects on our sprint planning, steering decisions, and readiness for Phase 3's HR Self-Service Portal."*

---

### `DEL-08` — Reflection on Planning & Progress
- **Action:** **Ensure `DEL-08` is included in the submitted portfolio** (teacher flagged it missing in MS3!). Add a short **"How I Steered the Plan"** subsection so the teacher sees active management (not just a static schedule):
  > *"During Weeks 1–2, I actively steered the project plan when the live CS2 environment could not yet be replaced: rather than stalling, I introduced a `--mode local` adapter layer in `Scripts/lifecycle.py` and validated Terraform offline (`terraform validate`). This preserved sprint velocity while protecting live CS2 workloads until the Week 3 AWS cutover."*

---

### `DEL-09` — Functional HR Self-Service Portal + Dockerfiles
- **Action:** Update the template date (`Nov 25, 2026` → actual date). Add an honest note on `X-Portal-Role` prototype headers.
- **Paste at the start of `DEL-09`:**
  > *"Until now, employee records in RDS (`DEL-03`) were managed via database queries or CLI scripts (`DEL-05`). To empower HR staff with self-service (`REQ-NCA-P3-04`, `REQ-NCA-P3-10`), `DEL-09` introduces a containerized 3-tier web portal (`hr-frontend` Nginx + `hr-api` Flask) running as non-root containers (`uid 101` and `uid 10001`). Note: For the MVP, server-side RBAC reads prototype `X-Portal-Role` headers; production deployment requires an OIDC/JWT reverse proxy to cryptographically verify user identity."*
- **Paste at the end of `DEL-09`:**
  > *"Now that the HR Portal is packaged into hardened Docker images, `DEL-10` defines the Kubernetes manifests required to orchestrate, scale, and segment it on our Multi-AZ `k3s` cluster."*

---

### `DEL-10` — Kubernetes Orchestration Manifests
- **Action:** Update template date (`Nov 25, 2026`). Explicitly reference `REQ-NCA-P3-06`, `REQ-NCA-P3-09`, and `REQ-NCA-P3-13`.
- **Paste at the start of `DEL-10`:**
  > *"Deploying the portal containers from `DEL-09` onto `k3s` (`k3s-Server`, `k3s-Agent-1a`, `k3s-Agent-1b`) requires declarative orchestration (`Portal/k8s/00`–`05`). These manifests enforce Zero Trust micro-segmentation (`default-deny-all` NetworkPolicies), automatic horizontal scaling (`hr-api-hpa` 2–6 pods @ 75% CPU), namespace RBAC (`dev-readonly-user`), and repeatable SSM-based CD deployment."*
- **Paste at the end of `DEL-10`:**
  > *"With the HR Portal running and segmented on `k3s`, we must be able to audit HR actions and troubleshoot failures centrally — which `DEL-11` implements through Promtail and Grafana Loki."*

---

### `DEL-11` — Log Management Configuration Document
- **Action:** Update template date (`Nov 25, 2026`). Explicitly reference `REQ-NCA-P3-05`. Update Section 3 ("Honest Hardening Gap") to note that **the `720h` retention + `compactor` gap has now been resolved in `IaC/monitoring_setup.sh` and verified live on `Monitoring-Server`!**
- **Paste at the end of `DEL-11`:**
  > *"With centralized logging (`DEL-11`) in place and 30-day GDPR retention enforced, `DEL-12` documents the portal's REST API contract to prepare for automated `k6` performance and load testing in `DEL-13`."*
