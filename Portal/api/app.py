"""Innovatech Solutions (CS3) - HR Self-Service Portal Backend API."""

from datetime import datetime, timezone
import hmac
import json
import os
import secrets
import subprocess
import sys
import time

from flask import Flask, Response, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
import pymysql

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
                    department VARCHAR(100) NOT NULL,
                    role VARCHAR(50) NOT NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'nieuw',
                    workspace_id VARCHAR(100) NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    offboarded_at DATETIME NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
        conn.commit()
    finally:
        conn.close()


def serialize_row(row: dict) -> dict:
    """Convert MySQL DATETIME objects to ISO-8601 strings for JSON output."""
    return {
        k: (v.isoformat() + "Z" if isinstance(v, datetime) else v)
        for k, v in row.items()
    }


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
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        return jsonify({"status": "ok", "database": "connected"}), 200
    except Exception as exc:
        return jsonify({"status": "degraded", "error": str(exc)}), 503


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
    emp_pass = os.environ.get("PORTAL_EMPLOYEE_PASSWORD") or admin_pass

    if email == admin_email and admin_pass and hmac.compare_digest(password, admin_pass):
        role = "hr-admin"
    elif emp_pass and hmac.compare_digest(password, emp_pass):
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT email FROM employees WHERE email = %s", (email,))
                row = cur.fetchone()
        finally:
            conn.close()
        if not row:
            log_audit("AUTH_LOGIN_FAILED", email, {"reason": "unknown_user"})
            return jsonify({"error": "Invalid email or password"}), 401
        role = "employee"
    else:
        log_audit("AUTH_LOGIN_FAILED", email, {"reason": "invalid_credentials"})
        return jsonify({"error": "Invalid email or password"}), 401

    token = _TOKEN_SERIALIZER.dumps({"email": email, "role": role})
    g.identity = {"email": email, "role": role}
    log_audit("AUTH_LOGIN_SUCCESS", email, {"portal_role": role})
    return jsonify({
        "token": token,
        "email": email,
        "portal_role": role,
        "expires_in": TOKEN_MAX_AGE_SECONDS,
    }), 200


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
    department = str(data.get("department", "")).strip()
    role = str(data.get("role", "")).strip().lower()

    if not name or not email or not department or role not in ALLOWED_ROLES:
        return jsonify({
            "error": "Invalid input. Required: first_name & surname (or name), email, department, and valid role.",
            "allowed_roles": sorted(ALLOWED_ROLES),
        }), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO employees (name, email, department, role, status) "
                "VALUES (%s, %s, %s, %s, 'nieuw')",
                (name, email, department, role),
            )
            new_id = cur.lastrowid
        conn.commit()
        log_audit("HR_ONBOARD_REQUEST", email, {"role": role, "department": department})
        return jsonify({"id": new_id, "name": name, "email": email, "status": "nieuw"}), 201
    except pymysql.err.IntegrityError:
        return jsonify({"error": f"Employee {email} already exists"}), 409
    finally:
        conn.close()


@app.route("/api/employees/<int:emp_id>", methods=["PUT"])
def update_employee(emp_id: int):
    denied = require_hr_admin()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    role = str(data.get("role", "")).strip().lower()
    department = str(data.get("department", "")).strip()

    if role not in ALLOWED_ROLES or not department:
        return jsonify({"error": "Valid department and role are required"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT email FROM employees WHERE id = %s", (emp_id,))
            existing = cur.fetchone()
            if not existing:
                return jsonify({"error": "Employee not found"}), 404
            cur.execute(
                "UPDATE employees SET role = %s, department = %s WHERE id = %s",
                (role, department, emp_id),
            )
        conn.commit()
        log_audit("HR_MOVER_UPDATE", existing["email"], {"new_role": role, "department": department})
        return jsonify({"id": emp_id, "role": role, "department": department}), 200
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
            cur.execute("UPDATE employees SET status = 'vertrekt' WHERE id = %s", (emp_id,))
        conn.commit()
        log_audit("HR_OFFBOARD_REQUEST", existing["email"], {"from": existing["status"], "to": "vertrekt"})
        return jsonify({"id": emp_id, "email": existing["email"], "status": "vertrekt"}), 200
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
WORKSPACE_SUBNET_ID=$(aws ec2 describe-subnets --region eu-central-1 --filters "Name=tag:Name,Values=Private-Web-1a" --query "Subnets[0].SubnetId" --output text)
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


# Auto-initialize schema on startup when DB_PASSWORD is available (v2)
if os.environ.get("DB_PASSWORD"):
    try:
        init_schema()
    except Exception as exc:
        print(f"Schema init deferred: {exc}", flush=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
