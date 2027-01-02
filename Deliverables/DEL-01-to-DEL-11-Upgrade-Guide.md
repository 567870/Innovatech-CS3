# Copy-Paste Upgrade & Screenshot Guide (`DEL-01` – `DEL-19`)

**Purpose:** Use this guide to update your existing `DEL-01` – `DEL-11` Google Docs / Word files **without losing your existing screenshots or formatting**, and to capture every required live **AWS / `k3s` / Grafana / GitHub Actions screenshot** across **`DEL-01` – `DEL-19`** *before* running `terraform destroy`. It directly resolves the MS3 teacher feedback:
1. **Single Source of Truth:** Consistent resource names (`k3s-Server`, `k3s-Agent-1a`, `k3s-Agent-1b`, `Monitoring-Server`, `GitHub-Self-Hosted-Runner`, `main-alb`, `main-mysql-db`).
2. **Terminology Fix:** Remove `"air-gapped"` for RDS everywhere and replace it with **`"isolated private DB subnets"`** (since `k3s` pods reach RDS on port `3306`).
3. **CS2 → CS3 On-Premise Explanation:** Explicitly explain why the CS2 on-premise component was retired in CS3.
4. **Narrative Coherence (`Toegankelijkheid`):** Add an opening **"Why This Exists / Story Context"** and a closing **"What Follows Next"** around your tables so every deliverable reads as one connected story.
5. **Comparison Criteria (`LU5`):** State the 5 evaluation criteria (Cost, SCP/Lab Constraints, Security, Operational Simplicity, Scalability) whenever justifying choices.
6. **Zero inline LO tags:** Keep `DEL-01` – `DEL-11` free of `LO1`–`LO6` tags; all LO mappings remain in `LEARNING-OUTCOMES-TRACKER.md`.

---

## New Diagrams Ready to Paste (Replace Old Architecture / Lifecycle Diagrams)

1. **`Deliverables/Diagrams/CS3-Unified-Cloud-k3s-Architecture.png`** — Insert into **`DEL-02`** (and optionally `DEL-03` / `DEL-10`). Shows `k3s-Server` + `k3s-Agent-1a/1b`, all 4 subnet tiers, Security Groups, `hr-frontend` (`:8080` / `:8081`), `hr-api` (HPA `2-6`), `Monitoring-Server` (`:3100` Loki `720h`, `:30081`), `GitHub-Self-Hosted-Runner` (`github-runner-least-privilege`), **AWS SES (`eu-central-1` `:443`)**, **Employee XFCE4/xRDP Workspaces (`:3389` via SSM)**, and **Isolated Private DB Subnets** (`10.0.30.0/24` & `10.0.31.0/24`).
2. **`Deliverables/Diagrams/CS3-Employee-Lifecycle-Process.png`** — Insert into **`DEL-01`**, **`DEL-05`**, and **`DEL-06`**. End-to-end process diagram (HR Portal `@innovatech.nl` + `Private Email` → RDS `employees` → `Dry Run` / `Run Live` → Joiner + **XFCE4 Desktop + AWS SES** / Mover / Soft Leaver / **Rehire** / Hard Leaver).
3. **`Deliverables/Diagrams/CS3-Portal-API-and-k6-Flow.png`** — Insert into **`DEL-12`** and **`DEL-14`** (clean high-resolution replacement for Mermaid request/load flow: Browser / `k6` → `main-alb` → `hr-frontend` → `hr-api` → RDS / AWS SES / SSM Runner / Monitoring).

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
- **Add Security Evolution Note (`github-runner-role`):**
  > *"Note on IAM Evolution: During initial Phase 1 prototyping (`DEL-03`), `github-runner-role` was temporarily attached to `AdministratorAccess` to avoid multi-service `AccessDenied` blockers while bootstrapping Terraform and CI/CD. During Phase 4 security hardening (`DEL-15`), `AdministratorAccess` was detached via Terraform and replaced with the scoped inline policy `github-runner-least-privilege` (restricting the runner strictly to `/innovatech/cs3/*` SSM parameters, `ssm:SendCommand`, `/innovatech/*` IAM users, `Component=workspace` EC2 instances, and `cs3-workspaces/*` Terraform state)."*
- **Paste before the Terraform files table:**
  > *"Building directly on the four-tier VPC and Multi-AZ `k3s` topology designed in `DEL-02`, the Terraform modules in `IaC/` (`00-providers.tf` through `11-budget.tf`) codify the exact network, security groups, RDS database, `k3s` cluster, monitoring host, self-hosted runner, and monthly budget so the entire foundation can be destroyed and rebuilt identically."*
- **Paste at the end of `DEL-03`:**
  > *"With the AWS foundation, `k3s` cluster, and persistent RDS database live from `DEL-03`, Phase 2 (`DEL-04`–`DEL-06`) builds the Identity Provider, employee lifecycle automation, and managed digital workspaces on top of it."*

---

### `DEL-04` — Configured Identity Provider
- **Action:** Expand brief text (currently ~353 words) with clear narrative glue and explicit `REQ-NCA-P3-09` & `REQ-NCA-P3-10` context.
- **Paste at the start of `DEL-04`:**
  > *"Now that `DEL-03` has provisioned the core AWS infrastructure, users and services need controlled access. Because Fontys AWS Academy SCPs block AWS IAM Identity Center (SSO), we evaluated alternatives against our comparison criteria (SCP compatibility, least privilege, and zero inline user policies) and implemented group-based RBAC via AWS IAM Groups across six realistic company roles (`ino-all-employees` with ABAC `ssm:StartSession` scoped strictly to `aws:ResourceTag/EmployeeEmail = ${aws:username}`, `ino-engineering`, `ino-platform-engineering`, `ino-hr`, `ino-support`, `ino-finance`, `ino-security`) in `IaC/03-security.tf`. Static IAM console passwords and access keys are intentionally not auto-minted for employees to avoid standing credentials; in production, an OIDC IdP / IAM Identity Center federates these role groups and issues ephemeral STS sessions."*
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
  > *"Triggered automatically by `Scripts/lifecycle.py` (`DEL-05`), `Scripts/workspaces/` provisions a dedicated Ubuntu 24.04 EC2 workspace for each active employee (`REQ-NCA-P3-02`, `REQ-NCA-P3-03`). I selected Linux EC2 + XFCE4/xRDP + Ansible via SSM over AWS WorkSpaces/Windows based on my comparison criteria (SCP availability, cost, and automated configuration repeatability). Every workspace shares the employee's unified personal password via a one-way glibc `$6$` SHA-512 Linux shadow hash (`linux_password_hash`) computed alongside the portal PBKDF2 hash in RDS (zero plaintext stored anywhere, and synchronized live to running workspaces via SSM on password change/reset), enforces a mandatory security baseline (UFW default-deny incoming, SSH hardening, `unattended-upgrades`, non-root user), serves XFCE over authenticated SSM port-forwarding (`localhost:3389`), and is verified via SSM (`wait_until_hardened`: checking `ufw`, `xrdp`, and `/var/lib/innovatech-workspace-ready.json`) before transitioning the employee to `actief`."*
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
  > *"Until now, employee records in RDS (`DEL-03`) were managed via database queries or CLI scripts (`DEL-05`). To empower both HR admins and employees with role-scoped self-service (`REQ-NCA-P3-04`, `REQ-NCA-P3-10`), `DEL-09` introduces a containerized 3-tier web portal (`hr-frontend` Nginx + `hr-api` Flask) running as non-root containers (`uid 101` and `uid 10001`). The portal enforces authenticated `POST /api/auth/login` with signed `HMAC-SHA256` Bearer tokens, per-employee hashed Portal passwords (`password_hash`) with offboarded/archived login blocking (`403`), a **Glass & Slate Vertical Split** layout (`Onboard New Employee` on the left with locked `@innovatech.nl` domain suffix + `Private Email`; `Identity & Access Sync` & **Active Employee Directory** on the right, plus separate GDPR **Archive** tab), `Options ▾` (`Edit Details`, `Reset Password`, `Offboard`), in-portal Offboard/Rehire confirmation modals, clickable **`System Online`** metrics modal (`/health` + `/api/system/status`), a dedicated **`My Profile`** view (`Change Password` + SSM RDP tunnel guide), prominent **`Dry Run`** (`PREVIEW_WELCOME_EMAIL`) and password-confirmed **`Run Live`** (which dispatches workspace automation and sends **AWS SES `eu-central-1` Welcome Emails** with `30s` auto-dismissing results). In full enterprise production, `/api/auth/login` is federated via an OIDC/JWT IdP (Keycloak/IAM Identity Center) and SES uses a DKIM/SPF/DMARC-verified company domain."*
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

---

## Master Live Screenshot Checklist (`DEL-01` – `DEL-19`) — Capture Before `terraform destroy`

> **Region Rule:** Make sure the AWS Console top-right region is set to **Europe (Frankfurt) `eu-central-1`** before taking `SS-01`–`SS-07` and `SS-15` (IAM & Route 53 & Billing are Global).  
> **Tip:** Save screenshots as `Deliverables/Screenshots/SS-01.png` ... `SS-18.png` so they can be pasted or embedded cleanly into the matching `DEL` documents.

| Screenshot ID | Target DEL(s) | Exact Screen / Command | What Must Be Clearly Visible in the Screenshot |
| :--- | :--- | :--- | :--- |
| **SS-01** | `DEL-02`, `DEL-03` | **AWS Console (`eu-central-1`) → VPC → Subnets & Route Tables** | `Main-VPC` (`10.0.0.0/16`), all 7 subnets (`Public-1a/1b`, `Private-App-1a/1b`, `Private-Mgmt-1a`, `Private-DB-1a/1b`), and the 3 route tables (`Public-Route-Table` → `igw`, `Private-Route-Table` → `nat`, `Isolated-DB-Route-Table` → `local` only). |
| **SS-02** | `DEL-03`, `DEL-10` | **AWS Console (`eu-central-1`) → EC2 → Instances** | All 5 running instances (`k3s-Server`, `k3s-Agent-1a`, `k3s-Agent-1b`, `Monitoring-Server`, `GitHub-Self-Hosted-Runner`) with **Private IPv4** filled, **Public IPv4 = `-`**, and **Key name = `-`** (Zero-SSH). |
| **SS-03** | `DEL-03`, `DEL-18` | **AWS Console (`eu-central-1`) → RDS → Databases → `main-mysql-db`** | **Connectivity & security** tab (`Publicly accessible: No`, `Endpoint: db.../main-mysql-db...`, `Port: 3306`, `main-db-sg`) + **Configuration** tab (`MySQL 8.0`, `db.t3.micro`, `20 GiB`, `Encrypted: Yes`). |
| **SS-04** | `DEL-03`, `DEL-12` | **AWS Console (Global) → Route 53 → Hosted zones → `innovatech.internal`** | Type = `Private hosted zone` associated with `Main-VPC`, listing `A` records: `db`, `monitoring`, `runner`, and `k3s` `.innovatech.internal`. |
| **SS-05** | `DEL-04`, `DEL-07` | **AWS Console (Global) → IAM → User groups & Roles** | 1) **User groups** (`SS-05.png`) showing all 7 groups (`ino-all-employees`, `ino-engineering`, `ino-platform-engineering`, `ino-hr`, `ino-support`, `ino-finance`, `ino-security`); 2) **Roles → `cs3-k3s-node-role`** (`SS-05-k3s-role.png`) showing `AmazonSSMManagedInstanceCore`, `cs3-k3s-read-db-password`, `cs3-k3s-lifecycle-iam`, and `cs3-k3s-ses-send-email`. |
| **SS-06** | `DEL-05`, `DEL-15` | **SSM Terminal on `GitHub-Self-Hosted-Runner` (`i-052512f39d2e5890d`)** | `python3 Scripts/lifecycle.py --mode aws --dry-run` (`SYNC_RUN_SUMMARY`) + denied checks (`AccessDenied` / `403 Forbidden`) proving Runner least privilege. |
| **SS-07** | `DEL-06`, `DEL-15` | **AWS Console (`eu-central-1`) → Systems Manager → Fleet Manager & State Manager** | **Fleet Manager → Managed nodes** (5 nodes `Online` with SSM Ping status) + **State Manager → `Innovatech-Automated-MultiNode-OS-Patching`** (`Success` status, `PatchGroup=Innovatech-Fleet`). |
| **SS-08** | `DEL-09`, `DEL-12`, `DEL-14`, `DEL-18` | **Browser:** `http://main-alb-1701791123.eu-central-1.elb.amazonaws.com` | Updated **Glass & Slate Vertical Split** HR Portal UI (`SS-08.png` Dry Run + `SS-08-live-run.png` `WELCOME_EMAIL_SENT`, `SS-08-login.png`, `SS-08-employee-profile.png`, `SS-08-archive.png`, `SS-08-offboard-modal.png`, `SS-08-offboard-dry-run.png`, `SS-08-live-confirm.png`, `SS-08-system-status.png`, and `SS-08-ses-email.png` AWS SES + Gmail inbox delivery). |
| **SS-09** | `DEL-09`, `DEL-10` | **GitHub Repo → Actions tab** | Green workflow runs (`15e86fb`+) for `Build & Push HR Portal Images` and `Deploy HR Portal to k3s`. |
| **SS-10** | `DEL-10`, `DEL-14`, `DEL-18` | **SSM Terminal on `k3s-Server` (`i-07e13ad516e13cb34`)** | `kubectl get nodes -o wide` (3 `Ready` nodes) + `kubectl get pods,svc,hpa,networkpolicy -n hr-portal -o wide`. |
| **SS-11** | `DEL-11`, `DEL-16` | **Grafana (`http://localhost:3000` via SSM port-forward)** | **Explore → Loki** query `{namespace="hr-portal", app="hr-api"} | json` showing parsed JSON audit logs (`action`, `actor_role` labels, no PII in labels). |
| **SS-12** | `DEL-13`, `DEL-14`, `DEL-19` | **SSM Terminal (`k6`) / GitHub Actions (`loadtest-k6.yml`)** | Post-auth `baseline.js` summary (`checks: 100%`, `p(95) < 500ms`, `0.00%` failed) & `stress.js` summary (`300` VUs, `p(95)=1.47s`, HPA `6/6`). |
| **SS-13** | `DEL-14` | **SSM Terminal on `k3s-Server`** | `kubectl delete pod`, immediate `{"database":"connected","status":"ok"}` response, and replacement `hr-api` pod `1/1 Running`. |
| **SS-14** | `DEL-15` | **SSM Terminal on `k3s-Server`** | `kubectl auth can-i` (`yes` in `dev`, `no` on delete/secrets) + `kubectl run nettest-dev` `curl` error (`Failed to connect ... port 5000`). |
| **SS-15** | `DEL-15` | **AWS Console (`eu-central-1`) → EC2 → Security Groups** | **Inbound rules** tab for `cs3-k3s-nodes-sg` (only `main-alb-sg` `:30080`, `main-monitoring-sg` `:30081/:9100`, `main-runner-sg` `:6443`) and `main-db-sg` (only `3306` from `cs3-k3s-nodes-sg` & `main-runner-sg`). |
| **SS-16** | `DEL-16` | **Prometheus (`http://localhost:9090` via SSM port-forward)** | **Status → Targets** (all 4 jobs `UP`, including `hr-api`) + **Alerts** page (4 active alert rules). |
| **SS-17** | `DEL-16`, `DEL-19` | **Grafana (`http://localhost:3000` via SSM port-forward)** | Imported `Monitoring/innovatech-cs3-dashboard.json` showing all 4 populated panels. |
| **SS-18** | `DEL-17` | **AWS Console (Global) → Billing and Cost Management** | 1) **Cost Explorer** (Last 30 days, Group by: `Service`, showing RDS + EC2 + VPC/Other); 2) **Budgets → `cs3-innovatech-monthly-budget`** (`$25.00` limit, 80% alert). |

---

## Step-by-Step AWS Console & Browser Screenshots (`SS-01` – `SS-05`, `SS-07` – `SS-09`, `SS-15`, `SS-18`)

- **SS-01 (VPC Subnets & Routes):**
  1. AWS Console (`eu-central-1`) → search **`VPC`** → **Subnets** → filter by `Main-VPC` (`10.0.0.0/16`). Capture screenshot showing all 7 subnets + CIDR blocks + AZs (`1a`/`1b`).
  2. Click **Route tables** → select **`Isolated-DB-Route-Table`** → open **Routes** tab (shows `10.0.0.0/16 -> local` only) and **Private-Route-Table** (shows `0.0.0.0/0 -> nat-...`). Capture screenshot.
- **SS-02 (EC2 Instances — Zero Public IPs / Zero SSH Keys):**
  1. AWS Console (`eu-central-1`) → **`EC2`** → **Instances**.
  2. Ensure columns **Name**, **Instance state**, **Instance type**, **Availability Zone**, **Public IPv4 address**, **Private IPv4 address**, and **Key name** are visible.
  3. Filter `Instance state = running` → capture all 5 instances (`k3s-Server`, `k3s-Agent-1a`, `k3s-Agent-1b`, `Monitoring-Server`, `GitHub-Self-Hosted-Runner`).
- **SS-03 (Private Encrypted RDS):**
  1. AWS Console (`eu-central-1`) → **`RDS`** → **Databases** → click **`main-mysql-db`**.
  2. Screenshot **Connectivity & security** tab (`Publicly accessible: No`, `main-db-sg`, `3306`) and **Configuration** tab (`MySQL 8.0`, `db.t3.micro`, `20 GiB`, `Storage encrypted: Yes`).
- **SS-04 (Private DNS):**
  1. AWS Console → **`Route 53`** → **Hosted zones** → click **`innovatech.internal`**.
  2. Capture the **Records** table clearly showing `db`, `monitoring`, `runner`, and `k3s` `.innovatech.internal` pointing to private `10.0.x.x` IPs.
- **SS-05 (IAM RBAC Groups & Scoped Roles):**
  1. AWS Console → **`IAM`** → **User groups** → screenshot the 7 `ino-*` groups (`/innovatech/`).
  2. Click **Roles** → **`github-runner-role`** → **Permissions** tab → screenshot showing `github-runner-least-privilege` + `AmazonSSMManagedInstanceCore` (and **no** `AdministratorAccess`).
  3. Click **Roles** → **`cs3-k3s-node-role`** → **Permissions** tab → screenshot showing `cs3-k3s-read-db-password`, `cs3-k3s-lifecycle-iam`, and `cs3-k3s-ses-send-email`.
- **SS-07 (SSM Zero-SSH Fleet & Weekly OS Patching):**
  1. AWS Console (`eu-central-1`) → **`Systems Manager`** → **Fleet Manager** → screenshot the 5 `Online` managed nodes.
  2. Left menu → **State Manager** → click **`Innovatech-Automated-MultiNode-OS-Patching`** → screenshot showing `Success` status and schedule (`Sunday 03:00 UTC`).
- **SS-08 (Live HR Portal UI — Updated Glass & Slate Vertical Layout + Optional Modals/SES):**
  1. Browser → open `http://main-alb-1701791123.eu-central-1.elb.amazonaws.com` → Hard Refresh (`Cmd+Shift+R`) → sign in as `hr@innovatech.nl`.
  2. Type a sample name on the left card (`Onboard New Employee`) so auto-username + `@innovatech.nl` lock show cleanly, click **`Dry Run`** (capturing `PREVIEW_WELCOME_EMAIL` within the 30s auto-hide window) or **`Run Live`** (`WELCOME_EMAIL_SENT`), and screenshot the full dashboard (`SS-08.png`).
  3. *(Optional extras for `DEL-09` / `DEL-14` / `DEL-15`)*:
     - **`SS-08-modals.png`**: Click `Options ▾ → Offboard` or open `Archive → Rehire` to capture the in-portal confirmation modal + Employee `My Profile` view.
     - **`SS-08-ses.png`**: AWS Console (`eu-central-1`) → **Amazon SES → Identities** showing verified sender/test email identities, plus received Welcome Email in inbox.
- **SS-09 (GitHub Actions CI/CD):**
  1. Browser → GitHub repo `567870/Innovatech-CS3` → **Actions** tab → screenshot green runs (`15e86fb`+) of `Build & Push HR Portal Images` and `Deploy HR Portal to k3s`.
- **SS-15 (Security Groups Inbound Rules):**
  1. AWS Console (`eu-central-1`) → **`EC2`** → **Security Groups** → click **`cs3-k3s-nodes-sg`** → **Inbound rules** tab → screenshot (`30080` from `main-alb-sg`, `30081`/`9100` from `main-monitoring-sg`, `6443` from `main-runner-sg`/self, **no SSH `22`**).
  2. Go back → click **`main-db-sg`** → **Inbound rules** tab → screenshot (`3306` strictly from `cs3-k3s-nodes-sg` and `main-runner-sg`).
- **SS-18 (Cost Explorer & Budget):**
  1. AWS Console → **`Billing and Cost Management`** → **Cost Explorer** → set Date Range = **Last 30 days** (or current billing period) and **Group by = Service** → screenshot chart & service breakdown table.
  2. Left menu → **Budgets** → click **`cs3-innovatech-monthly-budget`** → screenshot threshold (`$25.00`) and 80% alert status.

---

## Step-by-Step One-Line Commands & Expected Outcomes (`SS-06` – `SS-17`)

> **Important:** Every command block below is a **single line** safe for copy-pasting directly into an AWS SSM shell without multi-line buffer issues.

### 1. `SS-06` (+ Optional `DEL-15` Proof 6) — Runner (`i-052512f39d2e5890d`)
1. **Connect from your local terminal (PowerShell or Mac/Linux — 1 line):**
   ```bash
   aws ssm start-session --region eu-central-1 --target i-052512f39d2e5890d
   ```
2. **Run `lifecycle.py --dry-run` inside SSM (1 line):**
   ```bash
   cd /opt/innovatech-cs3 && DB_PASSWORD="$(aws ssm get-parameter --region eu-central-1 --name /innovatech/cs3/db_password --with-decryption --query 'Parameter.Value' --output text)" DB_HOST=db.innovatech.internal DB_USER=admin DB_NAME=labdb python3 Scripts/lifecycle.py --mode aws --dry-run
   ```
3. **Optional `DEL-15` Proof 6 denied-action check in the same session (1 line):**
   ```bash
   aws iam list-roles; aws rds describe-db-instances --region eu-central-1; aws s3 cp s3://tf-state-hamdan-2026-lab/cs3/terraform.tfstate /tmp/test.tfstate
   ```
4. **Expected Outcome:**
   - JSON line(s) containing `"mode": "aws"`, `"dry_run": true`, `"action": "SYNC_RUN_SUMMARY"`.
   - The 3 optional denied checks return `AccessDenied` / `403 Forbidden`.
5. Type `exit` to close the session.

### 2. `SS-10`, `SS-13`, `SS-14` — `k3s-Server` (`i-07e13ad516e13cb34`)
1. **Connect from your local terminal (PowerShell or Mac/Linux — 1 line):**
   ```bash
   aws ssm start-session --region eu-central-1 --target i-07e13ad516e13cb34
   ```
2. **Capture `SS-10` — Nodes, Pods, HPA, NetworkPolicies (1 line):**
   ```bash
   kubectl get nodes -o wide; echo "---"; kubectl get pods,svc,hpa,networkpolicy -n hr-portal -o wide
   ```
   - **Expected Outcome:** `3` `Ready` nodes (`ip-10-0-10-41`, `ip-10-0-10-171`, `ip-10-0-11-68`), `hr-api` & `hr-frontend` pods `1/1 Running`, `hr-api-hpa` (`2`–`6` pods), and NetworkPolicies (`default-deny-all`, `allow-frontend`, `allow-api`).
3. **Capture `SS-13` — Pod Self-Healing Test (1 line):**
   ```bash
   POD=$(kubectl get pods -n hr-portal -l app=hr-api -o jsonpath='{.items[0].metadata.name}') && echo "Deleting: $POD" && kubectl delete pod "$POD" -n hr-portal --wait=false && curl -s http://127.0.0.1:30080/health && echo "" && sleep 20 && kubectl get pods -n hr-portal -o wide
   ```
   - **Expected Outcome:** Immediate `{"database":"connected","status":"ok"}` during termination, followed by a replacement `hr-api-...` pod at `1/1 Running` (`0` restarts) within ~20s.
4. **Capture `SS-14` — RBAC Denial & NetworkPolicy Lateral-Movement Block (1 line):**
   ```bash
   kubectl auth can-i get pods -n dev --as=system:serviceaccount:dev:dev-readonly-user; kubectl auth can-i delete pods -n dev --as=system:serviceaccount:dev:dev-readonly-user; kubectl auth can-i get secrets -n hr-portal --as=system:serviceaccount:dev:dev-readonly-user; kubectl run nettest-dev -n dev --rm -it --restart=Never --image=curlimages/curl -- curl -m 3 -v http://hr-api.hr-portal.svc.cluster.local:5000/health
   ```
   - **Expected Outcome:** First command prints `yes`; next two print `no`; `curl` fails with `curl: (7) Failed to connect to hr-api.hr-portal.svc.cluster.local port 5000 after ... ms: Could not connect to server` (`pod "nettest-dev" deleted`).
5. Type `exit` to close the session.

### 3. `SS-12` — Post-Auth `k6` Load Test (`i-052512f39d2e5890d` or GitHub Actions)
- **Via GitHub Actions UI:** **Actions** → `Innovatech CS3 - k6 Performance & Load Test` → **Run workflow** (`baseline`).
- **Or via SSM on Runner (`i-052512f39d2e5890d`):**
  1. Connect (1 line):
     ```bash
     aws ssm start-session --region eu-central-1 --target i-052512f39d2e5890d
     ```
  2. Run `k6` baseline (1 line):
     ```bash
     cd /opt/innovatech-cs3 && TARGET_URL="http://main-alb-1701791123.eu-central-1.elb.amazonaws.com" PORTAL_ADMIN_PASSWORD="$(aws ssm get-parameter --region eu-central-1 --name /innovatech/cs3/db_password --with-decryption --query 'Parameter.Value' --output text)" k6 run Loadtests/baseline.js
     ```
- **Expected Outcome:** `checks: 100.00%` (including `✓ setup login 200` and `✓ unauthenticated returns 401`), `http_req_failed: 0.00%`, and `http_req_duration p(95) < 500ms` (~`22ms`–`40ms`).

### 4. `SS-16` — Prometheus Targets & Alert Rules (`Monitoring-Server`: `i-06c35352cc368053c`)
1. **Run port-forward from your local terminal (1 line) and keep open:**
   - **Windows PowerShell:**
     ```powershell
     aws ssm start-session --region eu-central-1 --target i-06c35352cc368053c --document-name AWS-StartPortForwardingSession --parameters '{\"portNumber\":[\"9090\"],\"localPortNumber\":[\"9090\"]}'
     ```
   - **macOS / Linux (`zsh` / `bash`):**
     ```bash
     aws ssm start-session --region eu-central-1 --target i-06c35352cc368053c --document-name AWS-StartPortForwardingSession --parameters '{"portNumber":["9090"],"localPortNumber":["9090"]}'
     ```
2. Open `http://localhost:9090` in your browser:
   - Screenshot **Status → Targets** (`all UP`, including `hr-api` on `:30081` and `k3s-nodes`).
   - Screenshot **Alerts** (`K3sNodeDown`, `HighNodeCPU`, `HighAPILatencyP95`, `HighAPIErrorRate`).
3. Press `Ctrl+C` in terminal when finished.

### 5. `SS-11` & `SS-17` — Grafana & Loki (`Monitoring-Server`: `i-06c35352cc368053c`)
1. **Run port-forward from your local terminal (1 line) and keep open:**
   - **Windows PowerShell:**
     ```powershell
     aws ssm start-session --region eu-central-1 --target i-06c35352cc368053c --document-name AWS-StartPortForwardingSession --parameters '{\"portNumber\":[\"3000\"],\"localPortNumber\":[\"3000\"]}'
     ```
   - **macOS / Linux (`zsh` / `bash`):**
     ```bash
     aws ssm start-session --region eu-central-1 --target i-06c35352cc368053c --document-name AWS-StartPortForwardingSession --parameters '{"portNumber":["3000"],"localPortNumber":["3000"]}'
     ```
2. Open `http://localhost:3000` (default initial login: `admin` / `admin`):
   - **For `SS-11`:** Go to **Explore** → select **Loki** → run `{namespace="hr-portal", app="hr-api"} | json` → **Expected Outcome:** JSON audit events with `action` and `actor_role` labels (no PII in indexed labels).
   - **For `SS-17`:** Go to **Dashboards → New → Import** → upload `Monitoring/innovatech-cs3-dashboard.json` → **Expected Outcome:** 4 populated panels (`HR API Request Rate`, `HR API Latency p95`, `k3s Nodes CPU Utilization`, `HR Portal Audit & Error Logs`).
3. Press `Ctrl+C` in terminal when finished.
