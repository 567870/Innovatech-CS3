"""Innovatech Solutions (CS3) - HR Self-Service Portal Backend API."""

from datetime import datetime, timezone
from email.message import EmailMessage
import hmac
import json
import os
import secrets
import smtplib
import ssl
import subprocess
import sys
import time

from flask import Flask, Response, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
import pymysql
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)

ALLOWED_ROLES = {
    "software-engineer",
    "platform-engineer",
    "hr-specialist",
    "customer-support",
    "finance-ops",
    "security-analyst",
}
ADMIN_PORTAL_ROLES = {"hr-admin", "admin"}
TOKEN_MAX_AGE_SECONDS = 28800  # 8 hours

# Signing secret from Kubernetes Secret / env (ephemeral fallback for local dev only)
_SIGNING_SECRET = (
    os.environ.get("PORTAL_AUTH_SECRET")
    or os.environ.get("DB_PASSWORD")
    or secrets.token_hex(32)
)
_TOKEN_SERIALIZER = URLSafeTimedSerializer(_SIGNING_SECRET, salt="innovatech-hr-portal-auth")

# Prometheus metrics (REQ-NCA-P3-05 & Flavor A)
REQUEST_COUNT = Counter(
    "hr_api_requests_total", "Total HTTP requests", ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "hr_api_request_duration_seconds", "HTTP request latency", ["endpoint"]
)


def log_audit(action: str, target_email: str, details: dict) -> None:
    """Emit structured UTC JSON audit logs to stdout for Loki/Promtail."""
    identity = getattr(g, "identity", None) or {}
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "component": "hr-portal-api",
        "actor_role": identity.get("role", "anonymous"),
        "actor_email": identity.get("email", "unknown"),
        "action": action,
        "target_employee": target_email,
        "details": details,
    }
    print(json.dumps(entry), flush=True)


def get_db_connection():
    """Open a short-lived MySQL 8.0 connection to RDS (labdb) in isolated private DB subnets."""
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "db.innovatech.internal"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "admin"),
        password=os.environ["DB_PASSWORD"],
        database=os.environ.get("DB_NAME", "labdb"),
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
    )


def init_schema() -> None:
    """Ensure the shared employees table exists (matches Scripts/lifecycle.py)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS employees (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    private_email VARCHAR(255) NULL,
                    department VARCHAR(100) NOT NULL,
                    role VARCHAR(50) NOT NULL,
                    password_hash VARCHAR(255) NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'nieuw',
                    workspace_id VARCHAR(100) NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    offboarded_at DATETIME NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cur.execute("SHOW COLUMNS FROM employees LIKE 'password_hash'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN password_hash VARCHAR(255) NULL AFTER role")
            cur.execute("SHOW COLUMNS FROM employees LIKE 'private_email'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN private_email VARCHAR(255) NULL AFTER email")
        conn.commit()
    finally:
        conn.close()


def serialize_row(row: dict) -> dict:
    """Convert MySQL DATETIME objects to ISO-8601 strings and strip password hashes."""
    out = {}
    for k, v in row.items():
        if k == "password_hash":
            out["has_password"] = bool(v)
            continue
        out[k] = v.isoformat() + "Z" if isinstance(v, datetime) else v
    return out


def is_valid_email(value: str) -> bool:
    """Basic syntax validation for corporate and private email addresses."""
    if not value or any(ch.isspace() for ch in value) or value.count("@") != 1:
        return False
    local, domain = value.split("@", 1)
    return bool(local) and "." in domain and not domain.startswith(".") and not domain.endswith(".")


def send_welcome_email(
    recipient: str,
    full_name: str,
    work_email: str,
    temp_password: str,
    role: str,
    department: str,
    event_label: str = "New Onboarding",
) -> str:
    """Send onboarding/reset credentials to the employee's private email via SMTP."""
    if not recipient:
        return "skipped: no private email provided"

    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port_raw = os.environ.get("SMTP_PORT", "587").strip() or "587"
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "").strip()
    smtp_from = os.environ.get("SMTP_FROM", "").strip() or smtp_user
    portal_url = os.environ.get("PORTAL_PUBLIC_URL", "").strip() or "http://<portal-alb-url>"

    if not (smtp_host and smtp_user and smtp_password):
        return "skipped: SMTP not configured in Kubernetes secret hr-smtp-secret"

    msg = EmailMessage()
    msg["Subject"] = f"Welcome to Innovatech Solutions — Your HR Portal Account ({event_label})"
    msg["From"] = f"Innovatech HR Operations <{smtp_from}>"
    msg["To"] = recipient
    msg.set_content(
        f"Hello {full_name},\n\n"
        f"Welcome to Innovatech Solutions! Your digital employee account has been created ({event_label}).\n\n"
        f"Account Details:\n"
        f"  - HR Portal URL:      {portal_url}\n"
        f"  - Work Email:         {work_email}\n"
        f"  - Temporary Password: {temp_password}\n"
        f"  - Department:         {department}\n"
        f"  - Assigned Role:      {role}\n\n"
        f"Next Steps:\n"
        f"1. Sign in to the HR Self-Service Portal using your Work Email and Temporary Password.\n"
        f"2. Open 'My Profile' and change your temporary password immediately.\n"
        f"3. Once IT runs Identity & Access Sync, your managed Ubuntu EC2 Workspace ID will appear in your profile.\n\n"
        f"Best regards,\n"
        f"Innovatech Solutions — People Operations & Cloud Platform Team\n"
    )

    try:
        port = int(smtp_port_raw)
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(smtp_host, port, timeout=12, context=ctx) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, port, timeout=12) as server:
                server.ehlo()
                server.starttls(context=ctx)
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        log_audit(
            "WELCOME_EMAIL_SENT",
            work_email,
            {"private_email": recipient, "event": event_label, "smtp_host": smtp_host},
        )
        return "sent"
    except Exception as exc:
        err_msg = str(exc).strip().replace("\n", " ")[:180]
        log_audit(
            "WELCOME_EMAIL_FAILED",
            work_email,
            {"private_email": recipient, "event": event_label, "smtp_host": smtp_host, "error": err_msg},
        )
        return f"failed: {err_msg}"


def authenticate_request():
    """Verify cryptographic Bearer token on protected endpoints (ignores spoofable headers)."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return jsonify({"error": "Unauthorized: valid Bearer token required"}), 401
    token = auth_header.split(" ", 1)[1].strip()
    try:
        payload = _TOKEN_SERIALIZER.loads(token, max_age=TOKEN_MAX_AGE_SECONDS)
    except SignatureExpired:
        return jsonify({"error": "Unauthorized: session token expired"}), 401
    except BadSignature:
        return jsonify({"error": "Unauthorized: invalid session token"}), 401

    g.identity = {
        "email": str(payload.get("email", "")).lower(),
        "role": str(payload.get("role", "")).lower(),
    }
    return None


def require_hr_admin():
    """Enforce authenticated server-side RBAC for HR administrative write endpoints."""
    unauth = authenticate_request()
    if unauth:
        return unauth
    if g.identity["role"] not in ADMIN_PORTAL_ROLES:
        return jsonify({"error": "Forbidden: hr-admin role required"}), 403
    return None


@app.before_request
def start_timer():
    g.start_time = time.perf_counter()
    g.identity = None


@app.after_request
def record_metrics(response):
    endpoint = request.endpoint or "unknown"
    if endpoint != "metrics":
        elapsed = time.perf_counter() - getattr(g, "start_time", time.perf_counter())
        REQUEST_COUNT.labels(request.method, endpoint, str(response.status_code)).inc()
        REQUEST_LATENCY.labels(endpoint).observe(elapsed)
    return response


@app.route("/health", methods=["GET"])
def health():
    started = time.perf_counter()
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        db_ms = round((time.perf_counter() - started) * 1000, 2)
        return jsonify({
            "status": "ok",
            "database": "connected",
            "db_latency_ms": db_ms,
            "api_pod": os.environ.get("HOSTNAME", "hr-api"),
            "auth_mode": "HMAC-SHA256 Bearer",
            "checked_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }), 200
    except Exception as exc:
        return jsonify({"status": "degraded", "error": str(exc)}), 503


@app.route("/api/system/status", methods=["GET"])
def system_status():
    """HR-admin-only live infrastructure breakdown for the System Online details modal."""
    denied = require_hr_admin()
    if denied:
        return denied

    started = time.perf_counter()
    db_ok = False
    db_ms = None
    counts = {"total": 0, "active": 0, "archived": 0}
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            db_ms = round((time.perf_counter() - started) * 1000, 2)
            db_ok = True
            if g.identity["role"] in ADMIN_PORTAL_ROLES:
                cur.execute(
                    "SELECT COUNT(*) AS total, "
                    "SUM(CASE WHEN status = 'uit_dienst' THEN 1 ELSE 0 END) AS archived "
                    "FROM employees"
                )
                row = cur.fetchone() or {}
                total = int(row.get("total") or 0)
                archived = int(row.get("archived") or 0)
                counts = {"total": total, "active": total - archived, "archived": archived}
        conn.close()
    except Exception:
        db_ok = False

    runner_state = "unknown"
    if g.identity["role"] in ADMIN_PORTAL_ROLES:
        try:
            import boto3
            ec2 = boto3.client("ec2", region_name=os.environ.get("AWS_REGION", "eu-central-1"))
            res = ec2.describe_instances(
                Filters=[
                    {"Name": "tag:Name", "Values": ["GitHub-Self-Hosted-Runner"]},
                    {"Name": "instance-state-name", "Values": ["running", "stopped", "pending"]},
                ]
            ).get("Reservations", [])
            if res and res[0].get("Instances"):
                inst = res[0]["Instances"][0]
                runner_state = f"{inst['State']['Name']} ({inst['InstanceId']})"
            else:
                runner_state = "not_found"
        except Exception:
            runner_state = "unavailable"

    return jsonify({
        "status": "ok" if db_ok else "degraded",
        "api_pod": os.environ.get("HOSTNAME", "hr-api"),
        "database": {"status": "connected" if db_ok else "disconnected", "latency_ms": db_ms},
        "auth_mode": "HMAC-SHA256 Bearer",
        "lifecycle_runner": runner_state,
        "directory_counts": counts if g.identity["role"] in ADMIN_PORTAL_ROLES else None,
        "checked_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }), 200


@app.route("/metrics", methods=["GET"])
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


@app.route("/api/auth/login", methods=["POST"])
def login():
    """Verify user credentials server-side and issue a signed expiring session token."""
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    admin_email = os.environ.get("PORTAL_ADMIN_EMAIL", "hr@innovatech.nl").strip().lower()
    admin_pass = os.environ.get("PORTAL_ADMIN_PASSWORD") or os.environ.get("DB_PASSWORD", "")

    if email == admin_email and admin_pass and hmac.compare_digest(password, admin_pass):
        role = "hr-admin"
    else:
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT email, status, password_hash FROM employees WHERE email = %s",
                    (email,),
                )
                row = cur.fetchone()
        finally:
            conn.close()
        if not row:
            log_audit("AUTH_LOGIN_FAILED", email, {"reason": "unknown_user"})
            return jsonify({"error": "Invalid email or password"}), 401
        if row["status"] in ("vertrekt", "uit_dienst"):
            log_audit("AUTH_LOGIN_DENIED_INACTIVE", email, {"status": row["status"]})
            return jsonify({"error": "Account is offboarded or archived; portal access revoked"}), 403
        emp_hash = row.get("password_hash") or ""
        emp_fallback = os.environ.get("PORTAL_EMPLOYEE_PASSWORD", "")
        valid_emp_pw = (
            bool(emp_hash and check_password_hash(emp_hash, password))
            or bool(not emp_hash and emp_fallback and hmac.compare_digest(password, emp_fallback))
        )
        if not valid_emp_pw:
            log_audit("AUTH_LOGIN_FAILED", email, {"reason": "invalid_credentials"})
            return jsonify({"error": "Invalid email or password"}), 401
        role = "employee"

    token = _TOKEN_SERIALIZER.dumps({"email": email, "role": role})
    g.identity = {"email": email, "role": role}
    log_audit("AUTH_LOGIN_SUCCESS", email, {"portal_role": role})
    return jsonify({
        "token": token,
        "email": email,
        "portal_role": role,
        "expires_in": TOKEN_MAX_AGE_SECONDS,
    }), 200


@app.route("/api/auth/change-password", methods=["POST"])
def change_own_password():
    """Allow an authenticated employee to change their own Portal password."""
    unauth = authenticate_request()
    if unauth:
        return unauth
    if g.identity["role"] in ADMIN_PORTAL_ROLES:
        return jsonify({"error": "Admin password is managed via AWS SSM Parameter Store"}), 400

    data = request.get_json(silent=True) or {}
    current_pw = str(data.get("current_password", ""))
    new_pw = str(data.get("new_password", ""))
    if len(new_pw) < 8:
        return jsonify({"error": "New password must be at least 8 characters"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, password_hash, status FROM employees WHERE email = %s",
                (g.identity["email"],),
            )
            row = cur.fetchone()
            if not row or row["status"] in ("vertrekt", "uit_dienst"):
                return jsonify({"error": "Account unavailable"}), 403
            existing_hash = row.get("password_hash") or ""
            if existing_hash and not check_password_hash(existing_hash, current_pw):
                return jsonify({"error": "Current password is incorrect"}), 403
            cur.execute(
                "UPDATE employees SET password_hash = %s WHERE id = %s",
                (generate_password_hash(new_pw), row["id"]),
            )
        conn.commit()
        log_audit("AUTH_PASSWORD_CHANGED", g.identity["email"], {"self_service": True})
        return jsonify({"message": "Password updated successfully"}), 200
    finally:
        conn.close()


@app.route("/api/employees", methods=["GET"])
def list_employees():
    unauth = authenticate_request()
    if unauth:
        return unauth

    portal_role = g.identity["role"]
    portal_email = g.identity["email"]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            if portal_role in ADMIN_PORTAL_ROLES:
                cur.execute("SELECT * FROM employees ORDER BY id DESC")
                rows = cur.fetchall()
            elif portal_role == "employee" and portal_email:
                cur.execute("SELECT * FROM employees WHERE email = %s", (portal_email,))
                rows = cur.fetchall()
            else:
                return jsonify({"error": "Forbidden: insufficient portal role"}), 403
        return jsonify([serialize_row(r) for r in rows]), 200
    finally:
        conn.close()


@app.route("/api/employees", methods=["POST"])
def create_employee():
    denied = require_hr_admin()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    first_name = str(data.get("first_name", "")).strip()
    surname = str(data.get("surname", "")).strip()
    name = str(data.get("name", "")).strip() or f"{first_name} {surname}".strip()
    email = str(data.get("email", "")).strip().lower()
    private_email = str(data.get("private_email", "")).strip().lower() or None
    department = str(data.get("department", "")).strip()
    role = str(data.get("role", "")).strip().lower()
    raw_password = str(data.get("password", "")).strip()

    if not name or not is_valid_email(email) or not department or role not in ALLOWED_ROLES:
        return jsonify({
            "error": "Invalid input. Required: first_name & surname (or name), email, department, and valid role.",
            "allowed_roles": sorted(ALLOWED_ROLES),
        }), 400
    if private_email and not is_valid_email(private_email):
        return jsonify({"error": "Invalid private email address format."}), 400
    if raw_password and len(raw_password) < 8:
        return jsonify({"error": "Initial password must be at least 8 characters."}), 400

    initial_password = raw_password or secrets.token_urlsafe(9)
    pw_hash = generate_password_hash(initial_password)

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO employees (name, email, private_email, department, role, password_hash, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, 'nieuw')",
                (name, email, private_email, department, role, pw_hash),
            )
            new_id = cur.lastrowid
        conn.commit()
        log_audit("HR_ONBOARD_REQUEST", email, {"role": role, "department": department, "has_private_email": bool(private_email)})
        email_status = send_welcome_email(
            private_email, name, email, initial_password, role, department, "New Onboarding"
        )
        return jsonify({
            "id": new_id,
            "name": name,
            "email": email,
            "private_email": private_email,
            "status": "nieuw",
            "temporary_password": initial_password,
            "email_status": email_status,
        }), 201
    except pymysql.err.IntegrityError:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM employees WHERE email = %s", (email,))
            existing = cur.fetchone()
        if existing and existing.get("status") == "uit_dienst":
            return jsonify({
                "error": (
                    f"Employee {email} already exists in Archive. "
                    "You can rehire them by opening the Archive tab and clicking Rehire next to their record."
                )
            }), 409
        return jsonify({"error": f"Employee {email} already exists in the active directory."}), 409
    finally:
        conn.close()


@app.route("/api/employees/<int:emp_id>", methods=["PUT"])
def update_employee(emp_id: int):
    denied = require_hr_admin()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT name, email, private_email, role, department, status FROM employees WHERE id = %s", (emp_id,))
            existing = cur.fetchone()
            if not existing:
                return jsonify({"error": "Employee not found"}), 404
            if existing["status"] in ("vertrekt", "uit_dienst"):
                return jsonify({
                    "error": "Cannot edit an offboarding or archived employee; use Rehire in the Archive tab."
                }), 400

            name = str(data.get("name", existing["name"])).strip()
            email = str(data.get("email", existing["email"])).strip().lower()
            if "private_email" in data:
                private_email = str(data.get("private_email") or "").strip().lower() or None
            else:
                private_email = existing.get("private_email")
            role = str(data.get("role", existing["role"])).strip().lower()
            department = str(data.get("department", existing["department"])).strip()

            if not name or not is_valid_email(email) or role not in ALLOWED_ROLES or not department:
                return jsonify({"error": "Valid name, email, department, and role are required"}), 400
            if private_email and not is_valid_email(private_email):
                return jsonify({"error": "Invalid private email address format"}), 400

            cur.execute(
                "UPDATE employees SET name = %s, email = %s, private_email = %s, role = %s, department = %s WHERE id = %s",
                (name, email, private_email, role, department, emp_id),
            )
        conn.commit()
        log_audit(
            "HR_EMPLOYEE_UPDATED",
            email,
            {
                "previous_email": existing["email"],
                "new_name": name,
                "new_role": role,
                "department": department,
                "has_private_email": bool(private_email),
            },
        )
        return jsonify({
            "id": emp_id,
            "name": name,
            "email": email,
            "private_email": private_email,
            "role": role,
            "department": department,
        }), 200
    except pymysql.err.IntegrityError:
        return jsonify({"error": "Another employee already uses that email address"}), 409
    finally:
        conn.close()


@app.route("/api/employees/<int:emp_id>/reset-password", methods=["POST"])
def reset_employee_password(emp_id: int):
    """Allow HR admin to set or generate a new temporary Portal password for an employee."""
    denied = require_hr_admin()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    raw_password = str(data.get("password", "")).strip()
    send_email = bool(data.get("send_email", True))
    if raw_password and len(raw_password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    new_pw = raw_password or secrets.token_urlsafe(9)

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT name, email, private_email, role, department, status FROM employees WHERE id = %s", (emp_id,))
            existing = cur.fetchone()
            if not existing:
                return jsonify({"error": "Employee not found"}), 404
            if existing["status"] == "uit_dienst":
                return jsonify({"error": "Cannot reset password for archived employee"}), 400
            cur.execute(
                "UPDATE employees SET password_hash = %s WHERE id = %s",
                (generate_password_hash(new_pw), emp_id),
            )
        conn.commit()
        log_audit("HR_PASSWORD_RESET", existing["email"], {"id": emp_id})
        email_status = (
            send_welcome_email(
                existing.get("private_email"),
                existing["name"],
                existing["email"],
                new_pw,
                existing["role"],
                existing["department"],
                "Password Reset",
            )
            if send_email
            else "skipped: email notification disabled"
        )
        return jsonify({
            "id": emp_id,
            "email": existing["email"],
            "private_email": existing.get("private_email"),
            "temporary_password": new_pw,
            "email_status": email_status,
        }), 200
    finally:
        conn.close()


@app.route("/api/employees/<int:emp_id>/offboard", methods=["POST"])
def offboard_employee(emp_id: int):
    denied = require_hr_admin()
    if denied:
        return denied

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT email, status FROM employees WHERE id = %s", (emp_id,))
            existing = cur.fetchone()
            if not existing:
                return jsonify({"error": "Employee not found"}), 404
            if existing["status"] in ("vertrekt", "uit_dienst"):
                return jsonify({"error": "Employee is already offboarding or archived."}), 400
            cur.execute("UPDATE employees SET status = 'vertrekt' WHERE id = %s", (emp_id,))
        conn.commit()
        log_audit("HR_OFFBOARD_REQUEST", existing["email"], {"from": existing["status"], "to": "vertrekt"})
        return jsonify({"id": emp_id, "email": existing["email"], "status": "vertrekt"}), 200
    finally:
        conn.close()


@app.route("/api/employees/<int:emp_id>/rehire", methods=["POST"])
def rehire_employee(emp_id: int):
    """Reactivate an archived employee back to onboarding ('nieuw') with fresh Portal credentials."""
    denied = require_hr_admin()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    raw_password = str(data.get("password", "")).strip()
    if raw_password and len(raw_password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name, email, private_email, role, department, status FROM employees WHERE id = %s",
                (emp_id,),
            )
            existing = cur.fetchone()
            if not existing:
                return jsonify({"error": "Employee not found"}), 404
            if existing["status"] != "uit_dienst":
                return jsonify({"error": "Only archived employees can be rehired."}), 400

            role = str(data.get("role", existing["role"])).strip().lower()
            department = str(data.get("department", existing["department"])).strip()
            if "private_email" in data:
                private_email = str(data.get("private_email") or "").strip().lower() or None
            else:
                private_email = existing.get("private_email")
            if role not in ALLOWED_ROLES or not department:
                return jsonify({"error": "Valid role and department are required"}), 400
            if private_email and not is_valid_email(private_email):
                return jsonify({"error": "Invalid private email address format"}), 400

            new_pw = raw_password or secrets.token_urlsafe(9)
            cur.execute(
                "UPDATE employees SET status = 'nieuw', role = %s, department = %s, private_email = %s, "
                "password_hash = %s, offboarded_at = NULL, workspace_id = NULL WHERE id = %s",
                (role, department, private_email, generate_password_hash(new_pw), emp_id),
            )
        conn.commit()
        log_audit("HR_REHIRE_REQUEST", existing["email"], {"role": role, "department": department, "has_private_email": bool(private_email)})
        email_status = send_welcome_email(
            private_email,
            existing["name"],
            existing["email"],
            new_pw,
            role,
            department,
            "Employee Rehire",
        )
        return jsonify({
            "id": emp_id,
            "name": existing["name"],
            "email": existing["email"],
            "private_email": private_email,
            "role": role,
            "department": department,
            "status": "nieuw",
            "temporary_password": new_pw,
            "email_status": email_status,
        }), 200
    finally:
        conn.close()


@app.route("/api/lifecycle/run", methods=["POST"])
def run_lifecycle_sync():
    """Execute Scripts/lifecycle.py in dry-run or live AWS mode (requires password re-entry for live)."""
    denied = require_hr_admin()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    dry_run = bool(data.get("dry_run", True))

    if not dry_run:
        password = str(data.get("password", ""))
        expected = os.environ.get("PORTAL_ADMIN_PASSWORD") or os.environ.get("DB_PASSWORD", "")
        if not password or not expected or not hmac.compare_digest(password, expected):
            log_audit("LIFECYCLE_LIVE_DENIED", g.identity["email"], {"reason": "invalid_reauth_password"})
            return jsonify({"error": "Forbidden: valid password confirmation required for live run"}), 403

    script_path = os.path.join(os.path.dirname(__file__), "Scripts", "lifecycle.py")
    if not os.path.exists(script_path):
        script_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "Scripts", "lifecycle.py"))

    env = os.environ.copy()
    env.setdefault("WORKSPACE_SUBNET_ID", "dry-run-subnet")
    env.setdefault("WORKSPACE_SG_ID", "dry-run-sg")
    env.setdefault("WORKSPACE_INSTANCE_PROFILE", "cs3-workspace-profile")

    cmd = [
        sys.executable,
        script_path,
        "--mode",
        "aws",
        "--provision-workspaces",
        "--actor",
        g.identity["email"],
        "--audit-log",
        "/tmp/portal-lifecycle-audit.log",
    ]
    if dry_run:
        cmd.append("--dry-run")
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
        actions = []
        for line in proc.stdout.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    actions.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        if proc.returncode != 0:
            return jsonify({"error": "Lifecycle dry-run failed", "stderr": proc.stderr[-500:], "actions": actions}), 500
        log_audit("LIFECYCLE_SYNC_DRY_RUN", "SYSTEM", {"actions_count": len(actions)})
        return jsonify({"dry_run": True, "actions": actions}), 200

    # Live run:
    # 1) Run fast IAM reconciliation immediately if needed, and dispatch full Terraform/Ansible
    #    workspace provisioning asynchronously to GitHub-Self-Hosted-Runner via AWS SSM.
    import boto3
    region = os.environ.get("AWS_REGION", "eu-central-1")
    ec2 = boto3.client("ec2", region_name=region)
    ssm = boto3.client("ssm", region_name=region)

    runners = ec2.describe_instances(
        Filters=[
            {"Name": "tag:Name", "Values": ["GitHub-Self-Hosted-Runner"]},
            {"Name": "instance-state-name", "Values": ["running"]},
        ]
    ).get("Reservations", [])
    if not runners or not runners[0].get("Instances"):
        return jsonify({"error": "GitHub-Self-Hosted-Runner is not running; cannot provision workspaces."}), 503

    runner_id = runners[0]["Instances"][0]["InstanceId"]

    remote_script = """set -eu
REPO=/opt/innovatech-cs3
if [ ! -d "$REPO/.git" ]; then
  rm -rf "$REPO"
  git clone https://github.com/567870/Innovatech-CS3.git "$REPO"
fi
git -c safe.directory=$REPO -C $REPO fetch origin main
git -c safe.directory=$REPO -C $REPO reset --hard origin/main
cd $REPO
DB_PASSWORD=$(aws ssm get-parameter --region eu-central-1 --name /innovatech/cs3/db_password --with-decryption --query Parameter.Value --output text)
WORKSPACE_SUBNET_ID=$(aws ec2 describe-subnets --region eu-central-1 --filters "Name=cidr-block,Values=10.0.10.0/24" --query "Subnets[0].SubnetId" --output text)
WORKSPACE_SG_ID=$(aws ec2 describe-security-groups --region eu-central-1 --filters "Name=tag:Name,Values=sg-workspaces" --query "SecurityGroups[0].GroupId" --output text)
export DB_PASSWORD WORKSPACE_SUBNET_ID WORKSPACE_SG_ID
export WORKSPACE_INSTANCE_PROFILE="cs3-workspace-profile"
python3 Scripts/lifecycle.py --mode aws --provision-workspaces --actor "{actor}"
unset DB_PASSWORD
""".format(actor=g.identity["email"])

    resp = ssm.send_command(
        InstanceIds=[runner_id],
        DocumentName="AWS-RunShellScript",
        Parameters={"commands": [remote_script]},
    )
    ssm_cmd_id = resp["Command"]["CommandId"]
    log_audit("LIFECYCLE_SYNC_LIVE_DISPATCHED", "SYSTEM", {"runner_id": runner_id, "ssm_command_id": ssm_cmd_id})
    return jsonify({
        "dry_run": False,
        "ssm_command_id": ssm_cmd_id,
        "actions": [
            {
                "action": "DISPATCH_FULL_LIFECYCLE_AND_WORKSPACES",
                "target_employee": "ALL_PENDING",
                "details": {"runner_id": runner_id, "ssm_command_id": ssm_cmd_id},
            }
        ],
    }), 200


# Auto-initialize schema on startup when DB_PASSWORD is available (v3)
if os.environ.get("DB_PASSWORD"):
    try:
        init_schema()
    except Exception as exc:
        print(f"Schema init deferred: {exc}", flush=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
