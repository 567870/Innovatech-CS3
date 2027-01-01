"""Innovatech Solutions (CS3) - HR Self-Service Portal Backend API."""

from datetime import datetime, timezone
import json
import os
import time

from flask import Flask, Response, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
import pymysql

app = Flask(__name__)

ALLOWED_ROLES = {"developers", "platform-admins", "hr-staff", "support"}
ADMIN_PORTAL_ROLES = {"hr-admin", "admin"}

# Prometheus metrics (REQ-NCA-P3-05 & Flavor A)
REQUEST_COUNT = Counter(
    "hr_api_requests_total", "Total HTTP requests", ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "hr_api_request_duration_seconds", "HTTP request latency", ["endpoint"]
)


def log_audit(action: str, target_email: str, details: dict) -> None:
    """Emit structured UTC JSON audit logs to stdout for Loki/Promtail."""
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "component": "hr-portal-api",
        "actor_role": request.headers.get("X-Portal-Role", "anonymous"),
        "actor_email": request.headers.get("X-Portal-Email", "unknown"),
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


def require_hr_admin():
    """Enforce server-side RBAC for HR administrative write endpoints."""
    role = request.headers.get("X-Portal-Role", "").lower()
    if role not in ADMIN_PORTAL_ROLES:
        return jsonify({"error": "Forbidden: hr-admin or admin role required"}), 403
    return None


@app.before_request
def start_timer():
    g.start_time = time.perf_counter()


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


@app.route("/api/employees", methods=["GET"])
def list_employees():
    portal_role = request.headers.get("X-Portal-Role", "").lower()
    portal_email = request.headers.get("X-Portal-Email", "").strip().lower()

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
                return jsonify({"error": "Forbidden: provide valid X-Portal-Role"}), 403
        return jsonify([serialize_row(r) for r in rows]), 200
    finally:
        conn.close()


@app.route("/api/employees", methods=["POST"])
def create_employee():
    denied = require_hr_admin()
    if denied:
        return denied

    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    department = str(data.get("department", "")).strip()
    role = str(data.get("role", "")).strip().lower()

    if not name or not email or not department or role not in ALLOWED_ROLES:
        return jsonify({
            "error": "Invalid input. Required: name, email, department, and valid role.",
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
        return jsonify({"id": new_id, "email": email, "status": "nieuw"}), 201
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


# Auto-initialize schema on startup when DB_PASSWORD is available
if os.environ.get("DB_PASSWORD"):
    try:
        init_schema()
    except Exception as exc:
        print(f"Schema init deferred: {exc}", flush=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
