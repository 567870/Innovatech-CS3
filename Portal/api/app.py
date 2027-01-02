"""Innovatech Solutions (CS3) - HR Self-Service Portal Backend API."""

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
import threading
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

# Simple per-pod sliding-window rate limit for /api/auth/login & concurrency lock for Run Live
_LOGIN_ATTEMPTS: dict[str, list[float]] = {}
_LOGIN_LOCK = threading.Lock()
LOGIN_MAX_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 300
_SYNC_LOCK = threading.Lock()
_LAST_LIVE_DISPATCH_TS = 0.0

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
                    welcome_email_sent_at DATETIME NULL,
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
            cur.execute("SHOW COLUMNS FROM employees LIKE 'welcome_email_sent_at'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN welcome_email_sent_at DATETIME NULL AFTER workspace_id")
            cur.execute("SHOW COLUMNS FROM employees LIKE 'provisioned_email'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN provisioned_email VARCHAR(255) NULL AFTER workspace_id")
            cur.execute("SHOW COLUMNS FROM employees LIKE 'pending_cleanup_emails'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN pending_cleanup_emails TEXT NULL AFTER provisioned_email")
            cur.execute("SHOW COLUMNS FROM employees LIKE 'provisioned_role'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN provisioned_role VARCHAR(50) NULL AFTER provisioned_email")
            cur.execute("SHOW COLUMNS FROM employees LIKE 'linux_password_hash'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN linux_password_hash VARCHAR(255) NULL AFTER password_hash")
        conn.commit()
    finally:
        conn.close()


def serialize_row(row: dict) -> dict:
    """Convert MySQL DATETIME objects to ISO-8601 strings and strip all password hashes."""
    out = {}
    for k, v in row.items():
        if k == "password_hash":
            out["has_password"] = bool(v)
            continue
        if k == "linux_password_hash":
            continue
        out[k] = v.isoformat() + "Z" if isinstance(v, datetime) else v
    return out


_CRYPT64_CHARS = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def _to64(v: int, n: int) -> str:
    return "".join(_CRYPT64_CHARS[(v >> (6 * i)) & 0x3F] for i in range(n))


def hash_linux_password(password: str) -> str:
    """Generate a one-way glibc-compatible $6$ SHA-512 Linux shadow hash."""
    salt = "".join(secrets.choice(_CRYPT64_CHARS) for _ in range(16))
    pw_b = password.encode("utf-8")
    salt_b = salt.encode("ascii")

    ctx = hashlib.sha512(pw_b + salt_b)
    alt = hashlib.sha512(pw_b + salt_b + pw_b).digest()
    for _ in range(len(pw_b) // 64):
        ctx.update(alt)
    ctx.update(alt[: len(pw_b) % 64])
    cnt = len(pw_b)
    while cnt > 0:
        ctx.update(alt if (cnt & 1) else pw_b)
        cnt >>= 1
    dp_raw = ctx.digest()

    p_ctx = hashlib.sha512()
    for _ in range(len(pw_b)):
        p_ctx.update(pw_b)
    p_seq = (p_ctx.digest() * (len(pw_b) // 64 + 1))[: len(pw_b)]

    s_ctx = hashlib.sha512()
    for _ in range(16 + dp_raw[0]):
        s_ctx.update(salt_b)
    s_seq = (s_ctx.digest() * (len(salt_b) // 64 + 1))[: len(salt_b)]

    c = dp_raw
    for r in range(5000):
        r_ctx = hashlib.sha512()
        r_ctx.update(p_seq if (r & 1) else c)
        if r % 3:
            r_ctx.update(s_seq)
        if r % 7:
            r_ctx.update(p_seq)
        r_ctx.update(c if (r & 1) else p_seq)
        c = r_ctx.digest()

    order = [
        (0, 21, 42), (22, 43, 1), (44, 2, 23), (3, 24, 45), (25, 46, 4),
        (47, 5, 26), (6, 27, 48), (28, 49, 7), (50, 8, 29), (9, 30, 51),
        (31, 52, 10), (53, 11, 32), (12, 33, 54), (34, 55, 13), (56, 14, 35),
        (15, 36, 57), (37, 58, 16), (59, 17, 38), (18, 39, 60), (40, 61, 19),
        (62, 20, 41),
    ]
    encoded = "".join(_to64((c[a] << 16) | (c[b] << 8) | c[d], 4) for a, b, d in order)
    encoded += _to64(c[63], 2)
    return f"$6${salt}${encoded}"


def email_to_workspace_slug(email: str) -> str:
    local_part = email.strip().lower().split("@")[0]
    return re.sub(r"[^a-z0-9-]+", "-", local_part).strip("-")


def sync_workspace_password_ssm(email: str, workspace_id: str, linux_hash: str) -> None:
    """Push updated one-way $6$ shadow hash to an already-running EC2 workspace via SSM."""
    if not workspace_id or not linux_hash.startswith("$6$"):
        return
    slug = email_to_workspace_slug(email)
    if not slug:
        return
    try:
        import boto3
        ssm = boto3.client("ssm", region_name=os.environ.get("AWS_REGION", "eu-central-1"))
        cmd = f"usermod -p '{linux_hash}' '{slug}'"
        ssm.send_command(
            InstanceIds=[workspace_id],
            DocumentName="AWS-RunShellScript",
            Parameters={"commands": [cmd]},
        )
        log_audit("WORKSPACE_PASSWORD_SYNCED", email, {"workspace_id": workspace_id})
    except Exception as exc:
        log_audit("WORKSPACE_PASSWORD_SYNC_DEFERRED", email, {"workspace_id": workspace_id, "error": str(exc)[:120]})


def is_valid_email(value: str) -> bool:
    """Basic syntax validation for corporate and private email addresses."""
    if not value or any(ch.isspace() for ch in value) or value.count("@") != 1:
        return False
    local, domain = value.split("@", 1)
    return bool(local) and "." in domain and not domain.startswith(".") and not domain.endswith(".")


def get_ses_config() -> tuple[str, str, str]:
    """Return configured AWS SES region, verified sender address, and public portal URL."""
    region = os.environ.get("AWS_REGION", "eu-central-1").strip() or "eu-central-1"
    ses_from = (
        os.environ.get("SES_FROM_EMAIL", "").strip()
        or os.environ.get("SMTP_FROM", "").strip()
        or os.environ.get("SMTP_USER", "").strip()
    )
    portal_url = os.environ.get("PORTAL_PUBLIC_URL", "").strip() or "http://<portal-alb-url>"
    return region, ses_from, portal_url


def send_welcome_email(
    recipient: str,
    full_name: str,
    work_email: str,
    temp_password: str,
    role: str,
    department: str,
    event_label: str = "New Onboarding",
) -> tuple[str, dict]:
    """Send onboarding credentials to the employee's private email using AWS SES."""
    if not recipient:
        return "skipped", {"reason": "no_private_email"}

    region, ses_from, portal_url = get_ses_config()
    if not ses_from:
        return "skipped", {"reason": "SES_FROM_EMAIL not configured in SSM (/innovatech/cs3/ses_from_email)"}

    slug = email_to_workspace_slug(work_email)
    subject = f"Welcome to Innovatech Solutions — HR Portal & Workspace Setup ({event_label})"
    body_text = (
        f"Hello {full_name},\n\n"
        f"Welcome to Innovatech Solutions! Your HR Portal account is active and workspace setup has been initiated ({event_label}).\n\n"
        f"Account Details (One Unified Password for Portal & Workspace):\n"
        f"  - HR Portal URL:      {portal_url}\n"
        f"  - Work Email:         {work_email}\n"
        f"  - Desktop Username:   {slug}\n"
        f"  - Temporary Password: {temp_password}\n"
        f"  - Department:         {department}\n"
        f"  - Assigned Role:      {role}\n\n"
        f"Next Steps:\n"
        f"1. Sign in to the HR Self-Service Portal using your Work Email and Temporary Password.\n"
        f"2. Open 'My Profile' and change your temporary password immediately (this updates both your Portal & Ubuntu Desktop).\n"
        f"3. Once workspace setup finishes (~3-5 minutes), connect via SSM RDP (localhost:3389) using Desktop Username '{slug}' and this same password.\n\n"
        f"Best regards,\n"
        f"Innovatech Solutions — People Operations & Cloud Platform Team\n"
    )

    try:
        import boto3
        ses = boto3.client("ses", region_name=region)
        resp = ses.send_email(
            Source=f"Innovatech HR Operations <{ses_from}>",
            Destination={"ToAddresses": [recipient]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {"Text": {"Data": body_text, "Charset": "UTF-8"}},
            },
        )
        msg_id = resp.get("MessageId", "")
        log_audit(
            "WELCOME_EMAIL_SENT",
            work_email,
            {"private_email": recipient, "sender": ses_from, "provider": "aws-ses", "region": region, "message_id": msg_id},
        )
        return "sent", {"to_private_email": recipient, "from": ses_from, "region": region, "message_id": msg_id}
    except Exception as exc:
        err_msg = str(exc).strip().replace("\n", " ")[:200]
        log_audit(
            "WELCOME_EMAIL_FAILED",
            work_email,
            {"private_email": recipient, "sender": ses_from, "provider": "aws-ses", "region": region, "error": err_msg},
        )
        return "failed", {"to_private_email": recipient, "from": ses_from, "error": err_msg}


def authenticate_request():
    """Verify cryptographic Bearer token and enforce immediate DB-backed revocation."""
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

    email = str(payload.get("email", "")).lower()
    role = str(payload.get("role", "")).lower()
    admin_email = os.environ.get("PORTAL_ADMIN_EMAIL", "hr@innovatech.nl").strip().lower()

    # Enforce immediate session revocation if employee was offboarded/archived after token issue
    if email and email != admin_email:
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT status FROM employees WHERE email = %s", (email,))
                emp_row = cur.fetchone()
            if not emp_row or emp_row["status"] in ("vertrekt", "uit_dienst"):
                return jsonify({"error": "Session revoked: account is offboarded or archived"}), 403
        finally:
            conn.close()

    g.identity = {"email": email, "role": role}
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


@app.route("/livez", methods=["GET"])
def livez():
    """Lightweight Kubernetes liveness probe (does not fail on transient RDS outage)."""
    return jsonify({"status": "alive"}), 200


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


def _is_login_rate_limited(client_key: str) -> bool:
    now = time.time()
    with _LOGIN_LOCK:
        hits = [t for t in _LOGIN_ATTEMPTS.get(client_key, []) if now - t < LOGIN_WINDOW_SECONDS]
        _LOGIN_ATTEMPTS[client_key] = hits
        if len(hits) >= LOGIN_MAX_ATTEMPTS:
            return True
        hits.append(now)
        _LOGIN_ATTEMPTS[client_key] = hits
        return False


def _clear_login_attempts(client_key: str) -> None:
    with _LOGIN_LOCK:
        _LOGIN_ATTEMPTS.pop(client_key, None)


@app.route("/api/auth/login", methods=["POST"])
def login():
    """Verify user credentials server-side and issue a signed expiring session token."""
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    client_ip = (request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or request.remote_addr or "unknown")
    rate_key = f"{client_ip}:{email}"
    if _is_login_rate_limited(rate_key):
        log_audit("AUTH_RATE_LIMITED", email, {"client_ip": client_ip})
        return jsonify({"error": "Too many failed login attempts. Please wait 5 minutes."}), 429

    admin_email = os.environ.get("PORTAL_ADMIN_EMAIL", "hr@innovatech.nl").strip().lower()
    admin_pass = os.environ.get("PORTAL_ADMIN_PASSWORD") or os.environ.get("DB_PASSWORD", "")

    if email == admin_email and admin_pass and hmac.compare_digest(password, admin_pass):
        role = "hr-admin"
    else:
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT email, role, status, password_hash FROM employees WHERE email = %s",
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
        # Individual HR Specialists receive their own auditable hr-admin session; all other roles get employee
        role = "hr-admin" if str(row.get("role", "")).lower() == "hr-specialist" else "employee"

    _clear_login_attempts(rate_key)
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
    """Allow an authenticated employee (or hr-specialist) to change their unified Portal + Workspace password."""
    unauth = authenticate_request()
    if unauth:
        return unauth
    admin_email = os.environ.get("PORTAL_ADMIN_EMAIL", "hr@innovatech.nl").strip().lower()
    if g.identity["email"] == admin_email:
        return jsonify({"error": "Break-glass admin password is managed via AWS SSM Parameter Store"}), 400

    data = request.get_json(silent=True) or {}
    current_pw = str(data.get("current_password", ""))
    new_pw = str(data.get("new_password", ""))
    if len(new_pw) < 8:
        return jsonify({"error": "New password must be at least 8 characters"}), 400

    new_linux_hash = hash_linux_password(new_pw)
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, password_hash, status, workspace_id FROM employees WHERE email = %s",
                (g.identity["email"],),
            )
            row = cur.fetchone()
            if not row or row["status"] in ("vertrekt", "uit_dienst"):
                return jsonify({"error": "Account unavailable"}), 403
            existing_hash = row.get("password_hash") or ""
            if existing_hash and not check_password_hash(existing_hash, current_pw):
                return jsonify({"error": "Current password is incorrect"}), 403
            cur.execute(
                "UPDATE employees SET password_hash = %s, linux_password_hash = %s WHERE id = %s",
                (generate_password_hash(new_pw), new_linux_hash, row["id"]),
            )
        conn.commit()
        if row.get("workspace_id"):
            sync_workspace_password_ssm(g.identity["email"], row["workspace_id"], new_linux_hash)
        log_audit("AUTH_PASSWORD_CHANGED", g.identity["email"], {"self_service": True})
        return jsonify({"message": "Password updated for both HR Portal and Workspace"}), 200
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
    linux_hash = hash_linux_password(initial_password)

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO employees (name, email, private_email, department, role, password_hash, linux_password_hash, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, 'nieuw')",
                (name, email, private_email, department, role, pw_hash, linux_hash),
            )
            new_id = cur.lastrowid
        conn.commit()
        log_audit("HR_ONBOARD_REQUEST", email, {"role": role, "department": department, "has_private_email": bool(private_email)})
        return jsonify({
            "id": new_id,
            "name": name,
            "email": email,
            "private_email": private_email,
            "status": "nieuw",
            "temporary_password": initial_password,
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
            cur.execute(
                "SELECT name, email, private_email, role, department, status, workspace_id, provisioned_email, pending_cleanup_emails "
                "FROM employees WHERE id = %s",
                (emp_id,),
            )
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

            email_changed = email != existing["email"]
            try:
                stale_list = json.loads(existing.get("pending_cleanup_emails") or "[]")
            except Exception:
                stale_list = []
            if not isinstance(stale_list, list):
                stale_list = []

            new_ws_id = existing.get("workspace_id")
            new_prov_email = existing.get("provisioned_email")
            if email_changed:
                old_identity = (existing.get("provisioned_email") or existing["email"]).strip().lower()
                had_provisioned = bool(
                    existing.get("workspace_id")
                    or existing.get("provisioned_email")
                    or existing["status"] == "actief"
                )
                if had_provisioned and old_identity and old_identity != email and old_identity not in stale_list:
                    stale_list.append(old_identity)
                new_ws_id = None
                new_prov_email = None
            stale_json = json.dumps(stale_list) if stale_list else None

            cur.execute(
                "UPDATE employees SET name = %s, email = %s, private_email = %s, role = %s, department = %s, "
                "workspace_id = %s, provisioned_email = %s, pending_cleanup_emails = %s WHERE id = %s",
                (name, email, private_email, role, department, new_ws_id, new_prov_email, stale_json, emp_id),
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
                "stale_identity_queued": email_changed and bool(stale_list),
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
    send_email = bool(data.get("send_email", False))
    if raw_password and len(raw_password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    new_pw = raw_password or secrets.token_urlsafe(9)
    new_linux_hash = hash_linux_password(new_pw)

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT name, email, private_email, role, department, status, workspace_id FROM employees WHERE id = %s", (emp_id,))
            existing = cur.fetchone()
            if not existing:
                return jsonify({"error": "Employee not found"}), 404
            if existing["status"] == "uit_dienst":
                return jsonify({"error": "Cannot reset password for archived employee"}), 400
            cur.execute(
                "UPDATE employees SET password_hash = %s, linux_password_hash = %s WHERE id = %s",
                (generate_password_hash(new_pw), new_linux_hash, emp_id),
            )
        conn.commit()
        if existing.get("workspace_id"):
            sync_workspace_password_ssm(existing["email"], existing["workspace_id"], new_linux_hash)
        log_audit("HR_PASSWORD_RESET", existing["email"], {"id": emp_id})
        email_status = "skipped"
        if send_email and existing.get("private_email"):
            email_status, _ = send_welcome_email(
                existing["private_email"],
                existing["name"],
                existing["email"],
                new_pw,
                existing["role"],
                existing["department"],
                "Password Reset",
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
                "password_hash = %s, linux_password_hash = %s, offboarded_at = NULL, workspace_id = NULL, welcome_email_sent_at = NULL WHERE id = %s",
                (role, department, private_email, generate_password_hash(new_pw), hash_linux_password(new_pw), emp_id),
            )
        conn.commit()
        log_audit("HR_REHIRE_REQUEST", existing["email"], {"role": role, "department": department, "has_private_email": bool(private_email)})
        return jsonify({
            "id": emp_id,
            "name": existing["name"],
            "email": existing["email"],
            "private_email": private_email,
            "role": role,
            "department": department,
            "status": "nieuw",
            "temporary_password": new_pw,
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
        admin_email = os.environ.get("PORTAL_ADMIN_EMAIL", "hr@innovatech.nl").strip().lower()
        verified_live_pw = False
        if g.identity["email"] == admin_email:
            expected = os.environ.get("PORTAL_ADMIN_PASSWORD") or os.environ.get("DB_PASSWORD", "")
            verified_live_pw = bool(password and expected and hmac.compare_digest(password, expected))
        else:
            conn = get_db_connection()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT status, password_hash FROM employees WHERE email = %s", (g.identity["email"],))
                    actor_row = cur.fetchone()
                verified_live_pw = bool(
                    actor_row
                    and actor_row["status"] not in ("vertrekt", "uit_dienst")
                    and actor_row.get("password_hash")
                    and check_password_hash(actor_row["password_hash"], password)
                )
            finally:
                conn.close()
        if not verified_live_pw:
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

        # Preview AWS SES welcome emails for pending or retried hires with a private_email
        region, ses_from, portal_url = get_ses_config()
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT name, email, private_email, role, department FROM employees "
                    "WHERE status IN ('nieuw', 'actief') AND private_email IS NOT NULL AND private_email <> '' "
                    "AND welcome_email_sent_at IS NULL ORDER BY id ASC"
                )
                pending_mails = cur.fetchall()
            for emp in pending_mails:
                actions.append({
                    "action": "PREVIEW_WELCOME_EMAIL",
                    "target_employee": emp["email"],
                    "details": {
                        "provider": f"AWS SES ({region})",
                        "from_sender": ses_from or "NOT_CONFIGURED (/innovatech/cs3/ses_from_email)",
                        "to_private_email": emp["private_email"],
                        "portal_url": portal_url,
                        "status": "Will issue temporary password & send on Run Live",
                    },
                })
        finally:
            conn.close()

        log_audit("LIFECYCLE_SYNC_DRY_RUN", "SYSTEM", {"actions_count": len(actions)})
        return jsonify({"dry_run": True, "actions": actions}), 200

    # Issue fresh unified Portal/Workspace credentials & send AWS SES welcome emails BEFORE
    # launching lifecycle.py on the runner so Terraform receives the exact matching $6$ hash!
    email_actions = []
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, email, private_email, role, department FROM employees "
                "WHERE status IN ('nieuw', 'actief') AND private_email IS NOT NULL AND private_email <> '' "
                "AND welcome_email_sent_at IS NULL ORDER BY id ASC"
            )
            pending_mails = cur.fetchall()
            for emp in pending_mails:
                fresh_pw = secrets.token_urlsafe(9)
                mail_state, mail_details = send_welcome_email(
                    emp["private_email"],
                    emp["name"],
                    emp["email"],
                    fresh_pw,
                    emp["role"],
                    emp["department"],
                    "Workspace Activation Dispatched",
                )
                if mail_state == "sent":
                    new_linux_hash = hash_linux_password(fresh_pw)
                    cur.execute(
                        "UPDATE employees SET password_hash = %s, linux_password_hash = %s, welcome_email_sent_at = UTC_TIMESTAMP() WHERE id = %s",
                        (generate_password_hash(fresh_pw), new_linux_hash, emp["id"]),
                    )
                    email_actions.append({
                        "action": "WELCOME_EMAIL_SENT",
                        "target_employee": emp["email"],
                        "details": mail_details,
                    })
                else:
                    email_actions.append({
                        "action": "WELCOME_EMAIL_FAILED" if mail_state == "failed" else "WELCOME_EMAIL_SKIPPED",
                        "target_employee": emp["email"],
                        "details": mail_details,
                    })
        conn.commit()
    finally:
        conn.close()

    # Live run concurrency guard to prevent overlapping Run Live dispatches
    global _LAST_LIVE_DISPATCH_TS
    if not _SYNC_LOCK.acquire(blocking=False):
        return jsonify({"error": "Conflict: another Live Sync dispatch is currently starting."}), 409
    try:
        if time.time() - _LAST_LIVE_DISPATCH_TS < 20:
            return jsonify({"error": "Live Sync was just dispatched seconds ago; please wait before re-running."}), 409

        # Live run: dispatch full Terraform/Ansible workspace provisioning asynchronously via SSM.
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
        _LAST_LIVE_DISPATCH_TS = time.time()
    finally:
        _SYNC_LOCK.release()

    ssm_cmd_id = resp["Command"]["CommandId"]
    log_audit("LIFECYCLE_SYNC_LIVE_DISPATCHED", "SYSTEM", {"runner_id": runner_id, "ssm_command_id": ssm_cmd_id})

    actions = [
        {
            "action": "DISPATCH_FULL_LIFECYCLE_AND_WORKSPACES",
            "target_employee": "ALL_PENDING",
            "details": {"runner_id": runner_id, "ssm_command_id": ssm_cmd_id},
        },
        *email_actions,
    ]

    return jsonify({
        "dry_run": False,
        "ssm_command_id": ssm_cmd_id,
        "actions": actions,
    }), 200


# Auto-initialize schema on startup when DB_PASSWORD is available (v3)
if os.environ.get("DB_PASSWORD"):
    try:
        init_schema()
    except Exception as exc:
        print(f"Schema init deferred: {exc}", flush=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
