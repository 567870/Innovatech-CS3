# DEL-15 — Security Implementation Report & Live Verification

**Project:** Innovatech-CS3 (`CS3-MA-NCA`)  
**Environment:** AWS `eu-central-1` (Frankfurt) — VPC `10.0.0.0/16` + `k3s` + RDS MySQL 8.0  
**Date Verified:** 2027-01-01  

---

## 1. Context & Security Architecture (Defense in Depth)

While `DEL-14` proved that the HR Portal scales and recovers from pod failures, availability without isolation leaves employee PII exposed. In `DEL-02` and `DEL-10`, we designed a Defense-in-Depth model across AWS subnets, Security Groups, and Kubernetes `NetworkPolicies`. This report proves — using exact commands and real denied-access outputs — which controls are actively enforced today and which prototype gaps remain for production.
1. **Cloud Network Segmentation (`IaC/02-network.tf`, `IaC/03-security.tf`):** 4 isolated subnet tiers (Public ALB, Private Web/App `k3s`, Private Management, Isolated Private DB), Zero-SSH administration (AWS SSM Session Manager only), and stateful Security Group chaining (`alb_sg` → `k3s_nodes_sg:30080` → `db_sg:3306`; `monitoring_sg` → `k3s_nodes_sg:30081` & `9100`).
2. **Kubernetes Micro-Segmentation (`Portal/k8s/04-networkpolicies.yaml`):** `default-deny-all` baseline in `hr-portal`, permitting only `hr-frontend` → `hr-api:5000` → RDS (`10.0.30.0/24`, `10.0.31.0/24`:`3306`), CoreDNS, EC2 IMDS (`169.254.169.254:80`), and external AWS API HTTPS (`443` for IAM/SSM/SES in `eu-central-1`, with `except: 10.0.0.0/16` so VPC lateral movement remains blocked).
3. **Kubernetes & Container Hardening (`01-api.yaml`, `02-frontend.yaml`, `05-rbac-dev.yaml`):** Non-root execution (`uid 10001` API, `uid 101` Nginx), `allowPrivilegeEscalation: false`, and namespace-scoped RBAC (`dev-readonly-user`).
4. **GDPR Log & Data Protection (`IaC/monitoring_setup.sh`, `Portal/k8s/06-promtail.yaml`):** EU-only region (`eu-central-1`), KMS/EBS/RDS encryption, Promtail low-cardinality labels (no PII in Loki labels), and Loki `720h` (30-day) retention + compactor.

---

## 2. Live Security Verification Proofs (Executed 2027-01-01)

### Proof 1: Kubernetes NetworkPolicy Blocks Lateral Movement
- **Test:** Launched an ephemeral pod (`nettest-dev`) inside the `dev` namespace and attempted to reach `http://hr-api.hr-portal.svc.cluster.local:5000/health`.
- **Actual Output:**
  ```text
  curl: (7) Failed to connect to hr-api.hr-portal.svc.cluster.local port 5000 after 8 ms: Could not connect to server
  pod "nettest-dev" deleted from dev namespace
  BLOCKED_AS_EXPECTED
  ```
- **Conclusion:** Cross-namespace lateral movement to `hr-api` is actively enforced and denied by `default-deny-all` + `allow-api`.

### Proof 2: Kubernetes RBAC Least-Privilege Enforcement (`dev-readonly-user`)
- **Test:** Executed `kubectl auth can-i` impersonating `system:serviceaccount:dev:dev-readonly-user`.
- **Actual Output:**
  ```text
  can-i get pods -n dev: yes
  can-i delete pods -n dev: no
  can-i get pods -n hr-portal: no
  can-i get secrets -n hr-portal: no
  ```
- **Conclusion:** Developers have read-only visibility in `dev` and zero access to delete workloads or read `hr-portal` secrets/pods.

### Proof 3: Public Isolation of `/metrics` Endpoint
- **Test:** Queried `http://main-alb-1701791123.eu-central-1.elb.amazonaws.com/metrics` from the public internet.
- **Actual Output:** Returned `<!DOCTYPE html>` (Nginx SPA fallback on `:8080` / NodePort `30080`), **not** Prometheus metrics.
- **Meanwhile (Internal):** `Monitoring-Server` (`10.0.20.235`) successfully scrapes `http://k3s.innovatech.internal:30081/metrics` (`hr-api -> up` in Prometheus) via `k3s_nodes_sg` restricted to `monitoring_sg`.

### Proof 4: Portal API Cryptographic Authentication & Password Re-Confirmation
- **Test 4a (Spoofed Header Rejection):** Sent `GET /api/employees` with `-H "X-Portal-Role: hr-admin"` and no Bearer token to `main-alb`.
- **Actual Output:**
  ```text
  HTTP_STATUS:401
  {"error":"Unauthorized: valid Bearer token required"}
  ```
- **Test 4b (Live Sync Password Re-Entry Check):** Sent `POST /api/lifecycle/run` (`dry_run: false`) with an invalid confirmation password using an active `hr-admin` Bearer token.
- **Actual Output:**
  ```text
  HTTP 403 {"error":"Forbidden: valid password confirmation required for live run"}
  ```
- **Test 4c (Per-Employee Password Isolation & Offboarded Account Revocation):** Attempted login as archived employee `daan.bakker@innovatech.nl` (`uit_dienst`), and created/authenticated active employee `sara.vandijk@innovatech.nl` with her own PBKDF2/scrypt `password_hash` (never exposed in JSON responses).
- **Actual Output:**
  ```text
  Archived login -> HTTP 403 {"error":"Account is offboarded or archived; portal access revoked"}
  Active employee -> 200 OK {"portal_role":"employee"} (read-only own record; self-service password change verified)
  ```
- **Zero-Inbound Desktop Access (`xrdp` over SSM):** Workspaces run `xfce4` + `xrdp` (`3389`) strictly behind `ufw default deny incoming` and Zero-Inbound `cs3-workspaces-sg`; RDP connections are permitted **only** over an authenticated AWS SSM port-forward tunnel (`localhost:3389`).

### Proof 5: Live Endpoint Security Baseline Verification (`ws-baba-ghanoush`)
- **Test:** Executed `ufw status`, `snap.amazon-ssm-agent` service check, and provisioning marker audit via AWS SSM on newly provisioned workspace `i-00b5f32b7c4577fe1` (`ws-baba-ghanoush`).
- **Actual Output:**
  ```text
  {"employee": "baba-ghanoush", "role": "customer-support", "baseline": "hardened", "status": "ready"}
  Status: active
  ● snap.amazon-ssm-agent.amazon-ssm-agent.service - active (running)
  ```
- **Conclusion:** Host firewall (`ufw`) is active (default-deny incoming) and Zero-SSH SSM management is verified operational before employee handoff.

### Proof 6: CI/CD Runner Least-Privilege Remediation (`github-runner-role`)
- **How It Was Originally & Why:** In Phase 1 (`DEL-03`), `github-runner-role` in `IaC/03-security.tf` was initially attached to `arn:aws:iam::aws:policy/AdministratorAccess` (`*:*`) alongside `AmazonSSMManagedInstanceCore` to accelerate early Terraform and multi-service CI/CD prototyping without `AccessDenied` blockers.
- **Why We Changed It:** Because `GitHub-Self-Hosted-Runner` executes CI/CD workflows (`deploy-portal.yml`, `loadtest-k6.yml`) and Portal-dispatched lifecycle commands (`lifecycle.py`), leaving `AdministratorAccess` meant any compromised runner or script could delete RDS, overwrite core `cs3/terraform.tfstate`, terminate `k3s` nodes, or escalate IAM privileges.
- **Remediation Implemented (`IaC/03-security.tf`):** Detached `AdministratorAccess` via `terraform apply` and attached inline policy `github-runner-least-privilege`, limiting the runner strictly to `/innovatech/cs3/*` SSM parameters, `ssm:SendCommand` (`AWS-RunShellScript`), read-only `ec2:Describe*`/`elbv2:DescribeLoadBalancers`, `/innovatech/*` IAM user/group actions, `iam:PassRole` for `cs3-workspace-role`, EC2 lifecycle scoped to `Component=workspace`, and S3 Terraform state objects strictly under `cs3-workspaces/*` + `workspaces.tfstate`.
- **Actual Live Allowed & Denied Results (`2027-01-02` via SSM on `i-052512f39d2e5890d`):**
  ```text
  # ALLOWED (CI/CD & Lifecycle continue working)
  arn:aws:sts::620893829899:assumed-role/github-runner-role/i-052512f39d2e5890d
  main-alb-1701791123.eu-central-1.elb.amazonaws.com
  /innovatech/cs3/db_password
  {"timestamp_utc": "2027-01-02T11:09:38Z", "actor": "lifecycle-bot", "mode": "aws", "dry_run": true, "target_employee": "SYSTEM", "action": "SYNC_RUN_SUMMARY", "details": {"total_changes": 0}}

  # DENIED (Out-of-scope blast radius blocked)
  $ aws iam list-roles
  aws: [ERROR]: An error occurred (AccessDenied) when calling the ListRoles operation: ... not authorized to perform: iam:ListRoles

  $ aws s3 cp s3://tf-state-hamdan-2026-lab/cs3/terraform.tfstate /tmp/test.tfstate
  fatal error: An error occurred (403) when calling the HeadObject operation: Forbidden

  $ aws rds describe-db-instances --region eu-central-1
  aws: [ERROR]: An error occurred (AccessDenied) when calling the DescribeDBInstances operation: ... not authorized to perform: rds:DescribeDBInstances

  $ aws ec2 terminate-instances --region eu-central-1 --instance-ids i-07e13ad516e13cb34 --dry-run
  aws: [ERROR]: An error occurred (UnauthorizedOperation) when calling the TerminateInstances operation: ... not authorized to perform: ec2:TerminateInstances on resource: .../instance/i-07e13ad516e13cb34
  ```
- **Conclusion:** Blast radius is now tightly contained — the runner still operates Portal workspaces, deployments, and `k6` pipelines normally while being cryptographically blocked from reading core IaC state, touching RDS, modifying IAM roles, or terminating `k3s` cluster nodes.

> **[SCREENSHOT GUIDE — Paste in Section 2]:**
> - **`SS-14`:** Terminal output showing `kubectl auth can-i` (`yes`/`no`), `curl: (7) Failed to connect ... after 8 ms`, and `HTTP 401` on spoofed header.
> - **`SS-15`:** AWS Console → EC2 → Security Groups (`cs3-k3s-nodes-sg` and `main-db-sg` inbound rules).
> - **`SS-07`:** AWS Systems Manager → State Manager (`Innovatech-Automated-MultiNode-OS-Patching`) + workspace `ufw status: active` output.

---

## 3. Honest Risk Evaluation & Residual Gaps

| Risk / Gap | Location | Current Impact | Recommended Remediation (Production) |
| :--- | :--- | :--- | :--- |
| **Portal Authentication (Remediated from Header Prototype)** | `Portal/api/app.py`, `Portal/frontend/index.html` | Replaced spoofable `X-Portal-Role` headers with `POST /api/auth/login` + signed `HMAC-SHA256` expiring Bearer tokens (`401` on missing/spoofed headers). *Next production step:* federate login via OIDC/Keycloak SSO. | Federated OIDC/SAML SSO (Keycloak / IAM Identity Center) when SCP allows. |
| **CI/CD Runner IAM Role (Remediated from `AdministratorAccess`)** | `IaC/03-security.tf` (`github-runner-role`) | Previously attached `AdministratorAccess` for Phase 1 prototyping; remediated on `2027-01-02` to `github-runner-least-privilege` and verified live (`AccessDenied` on IAM/RDS/core-state/k3s termination, see Proof 6). | Maintain current scoped inline policy; optionally narrow `ec2:RunInstances` to specific VPC/subnet ARNs in enterprise production. |
| **HTTP-Only ALB Listener** | `IaC/06-k3s-cluster.tf` | `alb_sg` allows TCP `443`, but `aws_lb_listener` listens on HTTP `:80` only (traffic to ALB is unencrypted). | Provision an ACM TLS certificate and HTTPS `:443` listener with `:80 → :443` redirect. |
| **Broad Security Group Egress (`0.0.0.0/0`)** | `IaC/03-security.tf` | `alb_sg`, `monitoring_sg`, `runner_sg`, and `k3s_nodes_sg` permit all outbound traffic. | Restrict egress to VPC CIDRs, HTTPS `443` (GHCR/apt/AWS APIs), and DNS `53`. |
| **Scoped `cs3-k3s-lifecycle-iam` & `cs3-k3s-ses-send-email` Policies** | `IaC/03-security.tf` | `cs3-k3s-lifecycle-iam` allows `iam:GetUser` on `user/*` while restricting mutations strictly to `/innovatech/*`, plus `ssm:SendCommand` for workspace orchestration; `cs3-k3s-ses-send-email` limits `ses:SendEmail`/`ses:SendRawEmail` strictly via `aws:RequestedRegion = eu-central-1`. | Further scope `ssm:SendCommand` to `GitHub-Self-Hosted-Runner` ARN and restrict `ses:FromAddress` to verified corporate domain ARNs in production. |
| **Transactional Email DMARC / SES Sandbox Enforcement** | AWS SES (`eu-central-1`) | University M365 blocks legacy `SMTP AUTH` (`535 5.7.139`), and `student.fontys.nl` enforces `v=DMARC1; p=reject; pct=100` (`-all` SPF), so SES Sandbox cannot spoof `@student.fontys.nl`. | Register/verify Sendcloud/Innovatech corporate domain in AWS SES with Easy DKIM + SPF + DMARC and request SES Production Access. |
| **Workspace Secret Isolation (Remediated from `DB_PASSWORD` Fallback)** | `Scripts/lifecycle.py`, `Portal/api/app.py`, `Portal/frontend/index.html`, `IaC/03-security.tf` | Workspaces previously fell back to `DB_PASSWORD` (shared with RDS and default HR admin). Remediated on `2027-01-02` to unify each employee's Portal & Ubuntu XFCE4/xRDP credentials around a **single personal password** stored strictly as one-way hashes in RDS (`password_hash` PBKDF2 + `linux_password_hash` glibc `$6$` SHA-512 shadow hash; zero plaintext stored anywhere, zero shared fallback, live SSM password sync on reset/change). | Enforce dedicated `PORTAL_ADMIN_PASSWORD` and `AUTH_SECRET` in Kubernetes Secret `hr-db-secret` alongside OIDC SSO. |
| **Stale Identity Cleanup & 30-Day Deletion IAM Scope (Remediated)** | `Portal/api/app.py`, `Scripts/lifecycle.py`, `IaC/03-security.tf` | Code audit identified that renaming `email` orphaned prior IAM/EC2 resources and `github-runner-least-privilege` / `cs3-k3s-lifecycle-iam` lacked `iam:DeleteLoginProfile` (causing `AccessDenied` on 30-day GDPR purge). Remediated via `pending_cleanup_emails` teardown in `lifecycle.py`, 30-day PII anonymization in RDS (`HARD_OFFBOARD_ANONYMIZE_RDS`), and `iam:DeleteLoginProfile` (scoped to `/innovatech/*`) in `IaC/03-security.tf`. | Apply updated `IaC/03-security.tf` policies via Terraform and validate 30-day hard purge in staging. |
| **Portal XSS, Session Revocation, Brute-Force & Tag-Escalation Hardening (Remediated)** | `Portal/frontend/index.html`, `Portal/api/app.py`, `IaC/03-security.tf` | Remediated inline `onclick` apostrophe/XSS risk by passing numeric `emp.id` only, added `10/5m` login rate limiting (`429`), enforced immediate RDS status revocation checks on Bearer tokens (no 8h post-offboard zombie tokens), enabled individual `hr-specialist` admin audit trails, and constrained `ec2:CreateTags` (`RunInstances`/`workspace`) + `ssm:SendCommand` (`k3s`/`workspace`). | Centralize login rate limiting via Redis when scaling past lab replica counts; apply updated `IaC/03-security.tf`. |
| **Lab Architectural Constraints (Intentionally Scoped)** | `IaC/05-database.tf`, `IaC/06-k3s-cluster.tf`, `IaC/03-security.tf` | `main-alb` remains HTTP `:80` (no owned public domain for AWS ACM TLS); `skip_final_snapshot = true` enables FinOps destroy/rebuild (`DEL-18` Runbook 3 requires pre-destroy employee offboarding); `ino-all-employees-workspace-ssm` enforces ABAC `ssm:StartSession` (`EmployeeEmail == ${aws:username}`) at the IAM group level, while static IAM console passwords / access keys are intentionally omitted so employees do not receive standing credentials without OIDC/IAM Identity Center SSO (blocked by Fontys AWS Academy SCP). | In production: register company domain + ACM HTTPS `:443`, set `skip_final_snapshot = false`, and broker browser RDP via IAM Identity Center / OIDC + Guacamole or Teleport. |

---

## What Follows Next

With functional resilience (`DEL-14`) and security enforcement (`DEL-15`) verified, `DEL-16` packages the live Prometheus alerts and Grafana dashboards used to observe these workloads continuously.
