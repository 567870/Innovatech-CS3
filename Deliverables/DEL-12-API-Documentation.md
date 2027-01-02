# DEL-12 — HR Self-Service Portal API Documentation

**Project:** Innovatech-CS3 (`CS3-MA-NCA`)  
**Component:** `Portal/api/app.py` (Flask + PyMySQL + Prometheus Client)  
**Base URL (via ALB):** `http://<main-alb-dns>` (internal Nginx reverse proxy on `:8080` → `http://hr-api:5000`)  
**Internal Metrics URL (Monitoring Subnet Only):** `http://k3s.innovatech.internal:30081/metrics` (`Nginx :8081` → `hr-api:5000/metrics`)  

---

## Context & Story Connection

In `DEL-09` through `DEL-11`, we containerized the 3-tier HR Self-Service Portal, deployed it onto Multi-AZ `k3s` (`k3s-Server`, `k3s-Agent-1a`, `k3s-Agent-1b`), and wired structured logging to Loki. For that portal to integrate reliably with both the frontend UI and the automated `k6` load-testing suite (`DEL-13`), its HTTP contract must be unambiguous. This document defines every endpoint, authentication header, schema, and audit log emitted by `Portal/api/app.py`.

```mermaid
flowchart LR
    Client["HR Browser / k6"] -->|HTTP :80| ALB["main-alb"]
    ALB -->|NodePort :30080| Nginx["hr-frontend (Nginx :8080)"]
    Nginx -->|/health & /api/*| API["hr-api (Flask + Boto3 :5000)"]
    API -->|TCP :3306| DB[("main-mysql-db (RDS)")]
    API -->|HTTPS :443 Run Live| SES["AWS SES + SSM Runner"]
    Prom["Prometheus (Monitoring-Server)"] -->|Internal :30081/metrics| Nginx
```

---

## 1. Authentication & Authorization Model (Signed Bearer Tokens)

> **Security Upgrade:**  
> `Portal/api/app.py` now verifies user credentials via `POST /api/auth/login` and issues a **cryptographically signed, 8-hour expiring Bearer token** (`itsdangerous.URLSafeTimedSerializer` with `HMAC-SHA256`). Spoofable `X-Portal-Role` client headers are **ignored** (`401 Unauthorized` without a valid Bearer token). In full enterprise production, `POST /api/auth/login` is federated via an OIDC/SAML IdP (Keycloak or AWS IAM Identity Center).

| Header / Endpoint | Required For | Behavior |
| :--- | :--- | :--- |
| `POST /api/auth/login` | Obtaining a session token | Verifies HR admin (`PORTAL_ADMIN_PASSWORD` / individual `hr-specialist` accounts) or per-employee PBKDF2 `password_hash` (blocks `vertrekt`/`uit_dienst` with `403`). Sliding-window rate limit enforces `10` attempts / `5 min` (`429` on brute-force). Returns `{ "token", "email", "portal_role", "expires_in": 28800 }`. |
| `POST /api/auth/change-password` | Employee password update | Authenticated `employee` or `hr-specialist` verifies `current_password` and updates both `password_hash` (PBKDF2) and `linux_password_hash` (glibc `$6$` SHA-512) (`new_password` >= 8 chars), plus syncs running workspaces via SSM (`workspace_sync`). |
| `Authorization: Bearer <token>` | All `/api/employees*` & `/api/system/status` endpoints | Verified server-side (`401` if missing/expired/invalid) with **live RDS status check** on DB-backed tokens so offboarded/archived sessions are revoked immediately (`403`) rather than staying valid for 8 hours. `hr-admin` (including individual `hr-specialist` accounts) can list/create/edit/reset-password/offboard; `employee` can only read their own record. |
| `GET /livez` vs `GET /health` | Kubernetes probes | `/livez` returns `200` whenever Flask is responsive (`livenessProbe`), while `/health` checks live RDS connectivity (`readinessProbe`) so a transient DB outage never crash-loops API pods. |

---

## 2. Allowed Domain Values

- **Allowed `role` values** (aligned with `Scripts/role_matrix.json`):
  - `software-engineer` (Engineering)
  - `platform-engineer` (Infrastructure & Cloud)
  - `hr-specialist` (Human Resources)
  - `customer-support` (Customer Support)
  - `finance-ops` (Finance)
  - `security-analyst` (Information Security)
- **Lifecycle `status` values** (managed across Portal & `Scripts/lifecycle.py`):
  - `nieuw` (set on `POST /api/employees`)
  - `actief` (set by `lifecycle.py` after IAM/workspace provisioning)
  - `vertrekt` (set on `POST /api/employees/<id>/offboard`)
  - `uit_dienst` (set by `lifecycle.py` after soft offboarding)

---

## 3. Endpoints Reference

### 3.1 Health Check — `GET /health`
Verifies Flask API availability and live connectivity to RDS MySQL (`SELECT 1`). Used by ALB target group health checks and Kubernetes readiness/liveness probes.

- **Auth required:** None
- **Responses:**
  - `200 OK`
    ```json
    {
      "status": "ok",
      "database": "connected",
      "db_latency_ms": 5.8,
      "api_pod": "hr-api-5cd8c6bf68-5kmqb",
      "auth_mode": "HMAC-SHA256 Bearer",
      "checked_at_utc": "2027-01-02T14:07:51Z"
    }
    ```
  - `503 Service Unavailable`
    ```json
    {
      "status": "degraded",
      "error": "<database error message>"
    }
    ```

### 3.1b Live Infrastructure Status (`hr-admin` Only) — `GET /api/system/status`
Powers the clickable **`System Online`** details modal in the HR Admin header without adding EC2 API overhead to `/health`. Hidden from the sign-in screen and normal `employee` view (`403 Forbidden` on non-admin tokens).
- **Headers:** `Authorization: Bearer <hr-admin-token>`
- **Responses:** `200 OK` (returns `api_pod`, `database` `status`/`latency_ms`, `auth_mode`, `lifecycle_runner`, `directory_counts`, `checked_at_utc`), `401 Unauthorized`, `403 Forbidden`.

---

### 3.2 Prometheus Metrics — `GET /metrics`
Exposes Prometheus metrics (`hr_api_requests_total`, `hr_api_request_duration_seconds`).

- **Public Access (`:8080` / ALB):** **Blocked** (not proxied on `:8080`).
- **Internal Access (`:8081` / NodePort `30081`):** Allowed strictly from `monitoring_sg` (`10.0.20.0/24`).
- **Response:** `200 OK` (`text/plain; version=0.0.4; charset=utf-8`).

---

### 3.3 List Employees — `GET /api/employees`
Returns all employees (for `hr-admin`/`admin`) or only the matching employee record (for `employee`).

- **Headers:**
- **Headers:** `Authorization: Bearer <token>`
- **Responses:**
  - `200 OK` *(Never returns `password_hash` or `linux_password_hash`; returns `"has_password": true|false` instead.)*
    ```json
    [
      {
        "id": 7,
        "name": "Sara Van Dijk",
        "email": "sara.vandijk@innovatech.nl",
        "department": "Engineering",
        "role": "software-engineer",
        "has_password": true,
        "status": "actief",
        "workspace_id": "i-0c0315d6e82ffa199",
        "created_at": "2027-01-02T14:07:55Z",
        "updated_at": "2027-01-02T14:09:03Z",
        "offboarded_at": null
      }
    ]
    ```
  - `401 Unauthorized` (`Unauthorized: valid Bearer token required`)

---

### 3.4 Onboard Employee (Joiner) — `POST /api/employees`
Creates a new employee record with `status = 'nieuw'`, optionally stores `private_email`, hashes their optional or auto-generated single personal password into both `password_hash` (PBKDF2) and `linux_password_hash` (one-way glibc `$6$` SHA-512 shadow hash for Ubuntu XFCE4/xRDP), returns `temporary_password` once in the `201` response, and emits an `HR_ONBOARD_REQUEST` UTC JSON audit log. Welcome email delivery is intentionally deferred until `POST /api/lifecycle/run` (previewed on `dry_run: true`, committed + sent via AWS SES `eu-central-1` before SSM provisioning on `dry_run: false`).

- **Headers:** `Authorization: Bearer <hr-admin-token>`, `Content-Type: application/json`
- **Request Body:** (`first_name` + `surname` or `name`; optional `private_email`; optional `password` >= 8 chars; UI auto-generates `email` and `department`)
  ```json
  {
    "first_name": "Sara",
    "surname": "Klaassen",
    "email": "sara.klaassen@innovatech.nl",
    "private_email": "sara.private@example.com",
    "department": "Human Resources",
    "role": "hr-specialist",
    "password": ""
  }
  ```
- **Responses:**
  - `201 Created`
    ```json
    {
      "id": 7,
      "name": "Sara Klaassen",
      "email": "sara.klaassen@innovatech.nl",
      "private_email": "sara.private@example.com",
      "status": "nieuw",
      "temporary_password": "<generated-or-provided-once>"
    }
    ```
  - `400 Bad Request` — Missing required field, invalid `role`, or password `< 8` characters
  - `403 Forbidden` (`Forbidden: hr-admin role required`)
  - `409 Conflict` (`Employee <email> already exists in the active directory.` or `Employee <email> already exists in Archive. You can rehire them by opening the Archive tab and clicking Rehire next to their record.`)

---

### 3.5 Update Employee Profile, Role & Department — `PUT /api/employees/<int:emp_id>`
Updates `name`, `email`, `private_email`, `role`, and `department` for an existing active/onboarding employee (used by the UI `Options ▾ → Edit Details` modal; blocked for `vertrekt`/`uit_dienst`) and emits an `HR_EMPLOYEE_UPDATED` UTC JSON audit log. If `email` changes after provisioning, `PUT` automatically queues the previous `provisioned_email` into `pending_cleanup_emails` and clears `workspace_id` so the next `Scripts/lifecycle.py` sync tears down the old IAM user and EC2 workspace cleanly before provisioning the new identity.

- **Headers:** `Authorization: Bearer <hr-admin-token>`, `Content-Type: application/json`
- **Request Body:**
  ```json
  {
    "name": "Sara Van Dijk",
    "email": "sara.vandijk@innovatech.nl",
    "private_email": "sara.private@example.com",
    "role": "software-engineer",
    "department": "Engineering"
  }
  ```
- **Responses:**
  - `200 OK`
  - `400 Bad Request` (`Valid name, email, department, and role are required`)
  - `403 Forbidden` (`Forbidden: hr-admin role required`)
  - `404 Not Found` (`Employee not found`)
  - `409 Conflict` (`Another employee already uses that email address`)

### 3.5b Reset Employee Password — `POST /api/employees/<int:emp_id>/reset-password`
Allows `hr-admin` to set or auto-generate a new temporary personal password for an active/onboarding employee, updating both `password_hash` and `linux_password_hash`, synchronizing any running workspace via SSM (`workspace_sync`), and logging `HR_PASSWORD_RESET` (blocked for `uit_dienst` archived employees). Can optionally trigger an AWS SES notice when `send_email: true`.

---

### 3.6 Offboard Employee (Leaver) — `POST /api/employees/<int:emp_id>/offboard`
Transitions an employee's `status` to `'vertrekt'` for downstream revocation by `Scripts/lifecycle.py`, immediately blocks further Portal sign-ins, and emits an `HR_OFFBOARD_REQUEST` UTC JSON audit log.

- **Headers:** `Authorization: Bearer <hr-admin-token>`
- **Responses:**
  - `200 OK`
    ```json
    {
      "id": 7,
      "email": "sara.vandijk@innovatech.nl",
      "status": "vertrekt"
    }
    ```
  - `403 Forbidden` (`Forbidden: hr-admin role required`)
  - `404 Not Found` (`Employee not found`)

### 3.6b Rehire Archived Employee — `POST /api/employees/<int:emp_id>/rehire`
Reactivates an archived (`uit_dienst`) employee back to `'nieuw'`, resets `offboarded_at`, `workspace_id`, and `welcome_email_sent_at`, optionally updates `role`/`department`/`private_email`, generates a new `temporary_password`, and emits `HR_REHIRE_REQUEST` to Loki so the next Lifecycle Sync restores their IAM group memberships, provisions a fresh workspace, and emails their welcome notice.

- **Headers:** `Authorization: Bearer <hr-admin-token>`, `Content-Type: application/json`
- **Responses:** `200 OK` (with `temporary_password`), `400 Bad Request` (`Only archived employees can be rehired.`), `403 Forbidden`, `404 Not Found`.

---

### 3.7 Trigger Lifecycle Sync — `POST /api/lifecycle/run`
Executes `Scripts/lifecycle.py --mode aws` in either `dry_run` preview mode or live IAM/RDS reconciliation mode.
- **`dry_run: true`:** Previews IAM/Workspace actions and appends `PREVIEW_WELCOME_EMAIL` entries for `'nieuw'` employees with `private_email` set. Sends no emails and makes no AWS changes.
- **`dry_run: false` (`Run Live`):** Requires password re-confirmation, issues fresh one-time personal passwords (committing both `password_hash` and `linux_password_hash` `$6$` to RDS), delivers Welcome Emails via **AWS SES (`eu-central-1`)** (`WELCOME_EMAIL_SENT` / `WELCOME_EMAIL_FAILED`), and then dispatches `Scripts/lifecycle.py` via SSM on the runner so the newly launched XFCE4/xRDP workspace uses that exact personal password.

- **Headers:** `Authorization: Bearer <hr-admin-token>`, `Content-Type: application/json`
- **Request Body:**
  ```json
  {
    "dry_run": true,
    "password": ""
  }
  ```
- **Responses:**
  - `200 OK` — Returns `{ "dry_run": true|false, "actions": [ ...UTC JSON audit objects... ] }`
  - `401 Unauthorized` — Missing/invalid Bearer token
  - `403 Forbidden` — Non-admin user or invalid password confirmation on live run (`dry_run: false`)

---

## 4. Structured Audit Log Format (Loki / Promtail)

Every mutating endpoint writes a single-line JSON log to `stdout`:

```json
{
  "timestamp_utc": "2027-01-02T14:07:55Z",
  "component": "hr-portal-api",
  "actor_role": "hr-admin",
  "actor_email": "hr@innovatech.nl",
  "action": "HR_ONBOARD_REQUEST",
  "target_employee": "sara.klaassen@innovatech.nl",
  "details": {
    "role": "hr-specialist",
    "department": "Human Resources"
  }
}
```

Promtail (`Portal/k8s/06-promtail.yaml`) extracts **only** `action` and `actor_role` as Loki labels; `actor_email` and `target_employee` remain inside the JSON body to enforce GDPR label minimization.

---

## What Follows Next

> **[SCREENSHOT GUIDE — Paste Here]:**
> - **`SS-04`:** AWS Console → Route 53 → Hosted Zones → `innovatech.internal` (showing internal `db`, `k3s`, `monitoring`, `runner` DNS records).
> - **`SS-08`:** Browser showing the live **Innovatech HR Portal** (`http://main-alb-1701791123.eu-central-1.elb.amazonaws.com`) logged in as `hr@innovatech.nl`, plus `GET /health` JSON (`{"database":"connected","status":"ok"}`).

With the API contract and audit format locked down here, `DEL-13` (`Loadtests/`) uses these exact endpoints (`POST /api/auth/login`, `/`, `/health`, `GET /api/employees`, and unauthenticated `401` checks) to benchmark baseline and breaking-point performance.
