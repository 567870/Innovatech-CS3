# DEL-15 — Security Implementation Report & Live Verification

**Project:** Innovatech-CS3 (`CS3-MA-NCA`)  
**Environment:** AWS `eu-central-1` (Frankfurt) — VPC `10.0.0.0/16` + `k3s` + RDS MySQL 8.0  
**Date Verified:** 2027-01-01  

---

## 1. Context & Security Architecture (Defense in Depth)

While `DEL-14` proved that the HR Portal scales and recovers from pod failures, availability without isolation leaves employee PII exposed. In `DEL-02` and `DEL-10`, we designed a Defense-in-Depth model across AWS subnets, Security Groups, and Kubernetes `NetworkPolicies`. This report proves — using exact commands and real denied-access outputs — which controls are actively enforced today and which prototype gaps remain for production.
1. **Cloud Network Segmentation (`IaC/02-network.tf`, `IaC/03-security.tf`):** 4 isolated subnet tiers (Public ALB, Private Web/App `k3s`, Private Management, Isolated Private DB), Zero-SSH administration (AWS SSM Session Manager only), and stateful Security Group chaining (`alb_sg` → `k3s_nodes_sg:30080` → `db_sg:3306`; `monitoring_sg` → `k3s_nodes_sg:30081` & `9100`).
2. **Kubernetes Micro-Segmentation (`Portal/k8s/04-networkpolicies.yaml`):** `default-deny-all` baseline in `hr-portal`, permitting only `hr-frontend` → `hr-api:5000` → RDS (`10.0.30.0/24`, `10.0.31.0/24`:`3306`), CoreDNS, EC2 IMDS (`169.254.169.254:80`), and external AWS IAM HTTPS (`443`, `except: 10.0.0.0/16` so VPC lateral movement remains blocked).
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
- **Note:** Prior to the Bearer-token upgrade, `2,158` unauthenticated requests in the initial `k6` baseline also returned `100%` `HTTP 403`.

### Proof 5: Live Endpoint Security Baseline Verification (`ws-baba-ghanoush`)
- **Test:** Executed `ufw status`, `snap.amazon-ssm-agent` service check, and provisioning marker audit via AWS SSM on newly provisioned workspace `i-00b5f32b7c4577fe1` (`ws-baba-ghanoush`).
- **Actual Output:**
  ```text
  {"employee": "baba-ghanoush", "role": "customer-support", "baseline": "hardened", "status": "ready"}
  Status: active
  ● snap.amazon-ssm-agent.amazon-ssm-agent.service - active (running)
  ```
- **Conclusion:** Host firewall (`ufw`) is active (default-deny incoming) and Zero-SSH SSM management is verified operational before employee handoff.

> **[SCREENSHOT GUIDE — Paste in Section 2]:**
> - **`SS-14`:** Terminal output showing `kubectl auth can-i` (`yes`/`no`), `curl: (7) Failed to connect ... after 8 ms`, and `HTTP 401` on spoofed header.
> - **`SS-15`:** AWS Console → EC2 → Security Groups (`cs3-k3s-nodes-sg` and `main-db-sg` inbound rules).
> - **`SS-07`:** AWS Systems Manager → State Manager (`Innovatech-Automated-MultiNode-OS-Patching`) + workspace `ufw status: active` output.

---

## 3. Honest Risk Evaluation & Residual Gaps

| Risk / Gap | Location | Current Impact | Recommended Remediation (Production) |
| :--- | :--- | :--- | :--- |
| **Portal Authentication (Remediated from Header Prototype)** | `Portal/api/app.py`, `Portal/frontend/index.html` | Replaced spoofable `X-Portal-Role` headers with `POST /api/auth/login` + signed `HMAC-SHA256` expiring Bearer tokens (`401` on missing/spoofed headers). *Next production step:* federate login via OIDC/Keycloak SSO. | Federated OIDC/SAML SSO (Keycloak / IAM Identity Center) when SCP allows. |
| **Over-Privileged CI/CD Runner IAM Role** | `IaC/03-security.tf` (`github-runner-role`) | Attached to `AdministratorAccess`, exceeding least privilege. | Replace `AdministratorAccess` with a scoped policy covering only Terraform state S3, EC2/RDS/VPC/IAM/SSM/ELB actions needed by CI/CD. |
| **HTTP-Only ALB Listener** | `IaC/06-k3s-cluster.tf` | `alb_sg` allows TCP `443`, but `aws_lb_listener` listens on HTTP `:80` only (traffic to ALB is unencrypted). | Provision an ACM TLS certificate and HTTPS `:443` listener with `:80 → :443` redirect. |
| **Broad Security Group Egress (`0.0.0.0/0`)** | `IaC/03-security.tf` | `alb_sg`, `monitoring_sg`, `runner_sg`, and `k3s_nodes_sg` permit all outbound traffic. | Restrict egress to VPC CIDRs, HTTPS `443` (GHCR/apt/AWS APIs), and DNS `53`. |
| **Scoped `cs3-k3s-lifecycle-iam` Policy** | `IaC/03-security.tf` | Allows `iam:GetUser` on `user/*` (needed by AWS IAM to check non-existent users) while restricting mutations (`CreateUser`, `DeleteUser`, `AddUserToGroup`) strictly to `/innovatech/*`, plus `ssm:SendCommand` for workspace orchestration. | Further scope `ssm:SendCommand` resource ARN to the specific `GitHub-Self-Hosted-Runner` instance and `AWS-RunShellScript` document in production. |

---

## What Follows Next

With functional resilience (`DEL-14`) and security enforcement (`DEL-15`) verified, `DEL-16` packages the live Prometheus alerts and Grafana dashboards used to observe these workloads continuously.
