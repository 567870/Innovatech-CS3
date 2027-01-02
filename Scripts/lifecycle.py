#!/usr/bin/env python3
"""
Innovatech Solutions (CS3) - Custom Employee Lifecycle Automation Engine
Covers: REQ-NCA-P3-01 (Joiner/Mover/Leaver, Idempotency, Dry-Run, UTC Audit Log)
        REQ-NCA-P3-02 & REQ-NCA-P3-03 (Automated Workspace Provisioning & Teardown)
        REQ-NCA-P3-09 (Strict Group-Based RBAC, Zero Inline User Policies)
"""

import argparse
import fcntl
import hashlib
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

BASE_DIR = Path(__file__).resolve().parent
ROLE_MATRIX_PATH = BASE_DIR / "role_matrix.json"
WORKSPACES_TF_DIR = BASE_DIR / "workspaces"
DEFAULT_AUDIT_LOG = BASE_DIR / "audit.log"
LOCAL_DB_PATH = BASE_DIR / "local_employees.db"
LOCAL_IAM_PATH = BASE_DIR / "local_iam_state.json"
LOCAL_WS_PATH = BASE_DIR / "local_workspaces_state.json"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_iso(dt: Optional[datetime] = None) -> str:
    return (dt or utc_now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def email_to_iam_username(email: str) -> str:
    """Convert corporate email to a clean AWS IAM username."""
    return email.strip().lower()


def email_to_workspace_slug(email: str) -> str:
    """Convert email to a safe Terraform/Linux slug (e.g., daan.bakker@innovatech.nl -> daan-bakker)."""
    local_part = email.strip().lower().split("@")[0]
    return re.sub(r"[^a-z0-9-]+", "-", local_part).strip("-")


class AuditLogger:
    """Writes structured JSON-lines UTC audit entries (Loki/Promtail ready)."""

    def __init__(self, log_path: Path, actor: str, mode: str, dry_run: bool):
        self.log_path = log_path
        self.actor = actor
        self.mode = mode
        self.dry_run = dry_run
        self.change_count = 0

    def record(self, target_employee: str, action: str, details: Dict[str, Any], is_mutation: bool = True) -> None:
        if is_mutation:
            self.change_count += 1
        entry = {
            "timestamp_utc": utc_iso(),
            "actor": self.actor,
            "mode": self.mode,
            "dry_run": self.dry_run,
            "target_employee": target_employee,
            "action": f"DRY_RUN:{action}" if (self.dry_run and is_mutation) else action,
            "details": details,
        }
        line = json.dumps(entry)
        print(line)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        if self.mode == "aws" and not self.dry_run:
            self._push_to_loki(entry, line)

    def _push_to_loki(self, entry: Dict[str, Any], raw_line: str) -> None:
        loki_url = os.environ.get("LOKI_PUSH_URL", "http://monitoring.innovatech.internal:3100/loki/api/v1/push")
        ts_ns = str(int(utc_now().timestamp() * 1_000_000_000))
        payload = {
            "streams": [
                {
                    "stream": {
                        "app": "lifecycle-engine",
                        "namespace": "hr-portal",
                        "action": str(entry.get("action", "UNKNOWN")),
                        "actor_role": "hr-admin",
                    },
                    "values": [[ts_ns, raw_line]],
                }
            ]
        }
        try:
            req = urllib.request.Request(
                loki_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2):
                pass
        except Exception:
            pass


# ==============================================================================
# DATABASE ADAPTERS (Local SQLite for offline testing | Live RDS MySQL for AWS)
# ==============================================================================

class LocalSQLiteDB:
    def __init__(self, db_path: Path):
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                department TEXT NOT NULL,
                role TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'nieuw',
                workspace_id TEXT NULL,
                provisioned_email TEXT NULL,
                provisioned_role TEXT NULL,
                pending_cleanup_emails TEXT NULL,
                private_email TEXT NULL,
                password_hash TEXT NULL,
                linux_password_hash TEXT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                offboarded_at TEXT NULL
            )
            """
        )
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(employees)").fetchall()}
        if "provisioned_email" not in cols:
            self.conn.execute("ALTER TABLE employees ADD COLUMN provisioned_email TEXT NULL")
        if "provisioned_role" not in cols:
            self.conn.execute("ALTER TABLE employees ADD COLUMN provisioned_role TEXT NULL")
        if "pending_cleanup_emails" not in cols:
            self.conn.execute("ALTER TABLE employees ADD COLUMN pending_cleanup_emails TEXT NULL")
        if "private_email" not in cols:
            self.conn.execute("ALTER TABLE employees ADD COLUMN private_email TEXT NULL")
        if "password_hash" not in cols:
            self.conn.execute("ALTER TABLE employees ADD COLUMN password_hash TEXT NULL")
        if "linux_password_hash" not in cols:
            self.conn.execute("ALTER TABLE employees ADD COLUMN linux_password_hash TEXT NULL")
        self.conn.commit()

    def seed_demo_data(self) -> None:
        old_date = (utc_now() - timedelta(days=35)).strftime("%Y-%m-%d %H:%M:%S")
        demo_rows = [
            ("Daan Bakker", "daan.bakker@innovatech.nl", "Engineering", "software-engineer", "nieuw", None, None),
            ("Sanne de Vries", "sanne.devries@innovatech.nl", "Infrastructure & Cloud", "platform-engineer", "actief", "i-mock-sanne-devries", None),
            ("Bram Jansen", "bram.jansen@innovatech.nl", "Customer Support", "customer-support", "vertrekt", "i-mock-bram-jansen", None),
            ("Lisa Vermeer", "lisa.vermeer@innovatech.nl", "Human Resources", "hr-specialist", "uit_dienst", None, old_date),
        ]
        for row in demo_rows:
            self.conn.execute(
                """
                INSERT OR IGNORE INTO employees (name, email, department, role, status, workspace_id, offboarded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                row,
            )
        self.conn.commit()

    def fetch_all_employees(self) -> List[Dict[str, Any]]:
        cur = self.conn.execute("SELECT * FROM employees ORDER BY id ASC")
        return [dict(r) for r in cur.fetchall()]

    def set_workspace_id(self, emp_id: int, workspace_id: str) -> None:
        now_str = utc_now().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute(
            "UPDATE employees SET workspace_id=?, updated_at=? WHERE id=?",
            (workspace_id, now_str, emp_id),
        )
        self.conn.commit()

    def set_provisioned_email(self, emp_id: int, email: str) -> None:
        now_str = utc_now().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute(
            "UPDATE employees SET provisioned_email=?, updated_at=? WHERE id=?",
            (email, now_str, emp_id),
        )
        self.conn.commit()

    def set_provisioned_role(self, emp_id: int, role: str) -> None:
        now_str = utc_now().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute(
            "UPDATE employees SET provisioned_role=?, updated_at=? WHERE id=?",
            (role, now_str, emp_id),
        )
        self.conn.commit()

    def clear_pending_cleanup(self, emp_id: int) -> None:
        now_str = utc_now().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute(
            "UPDATE employees SET pending_cleanup_emails=NULL, updated_at=? WHERE id=?",
            (now_str, emp_id),
        )
        self.conn.commit()

    def anonymize_hard_leaver(self, emp_id: int) -> None:
        now_str = utc_now().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute(
            "UPDATE employees SET name=?, email=?, private_email=NULL, password_hash=NULL, linux_password_hash=NULL, "
            "provisioned_email=NULL, provisioned_role=NULL, pending_cleanup_emails=NULL, updated_at=? WHERE id=?",
            ("Anonymized Former Employee", f"purged-{emp_id}@anonymized.local", now_str, emp_id),
        )
        self.conn.commit()

    def update_employee_status(
        self, emp_id: int, status: str, clear_workspace: bool = False, set_offboarded_at: bool = False
    ) -> None:
        now_str = utc_now().strftime("%Y-%m-%d %H:%M:%S")
        if clear_workspace and set_offboarded_at:
            self.conn.execute(
                "UPDATE employees SET status=?, workspace_id=NULL, offboarded_at=?, updated_at=? WHERE id=?",
                (status, now_str, now_str, emp_id),
            )
        else:
            self.conn.execute(
                "UPDATE employees SET status=?, updated_at=? WHERE id=?",
                (status, now_str, emp_id),
            )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


class RDSMySQLDB:
    def __init__(self) -> None:
        import pymysql
        import pymysql.cursors

        self.conn = pymysql.connect(
            host=os.environ.get("DB_HOST", "db.innovatech.internal"),
            port=int(os.environ.get("DB_PORT", "3306")),
            user=os.environ.get("DB_USER", "admin"),
            password=os.environ["DB_PASSWORD"],
            database=os.environ.get("DB_NAME", "labdb"),
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS employees (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    department VARCHAR(100) NOT NULL,
                    role VARCHAR(50) NOT NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'nieuw',
                    workspace_id VARCHAR(100) NULL,
                    provisioned_email VARCHAR(255) NULL,
                    provisioned_role VARCHAR(50) NULL,
                    pending_cleanup_emails TEXT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    offboarded_at DATETIME NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            cur.execute("SHOW COLUMNS FROM employees LIKE 'provisioned_email'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN provisioned_email VARCHAR(255) NULL AFTER workspace_id")
            cur.execute("SHOW COLUMNS FROM employees LIKE 'provisioned_role'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN provisioned_role VARCHAR(50) NULL AFTER provisioned_email")
            cur.execute("SHOW COLUMNS FROM employees LIKE 'pending_cleanup_emails'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN pending_cleanup_emails TEXT NULL AFTER provisioned_role")
            cur.execute("SHOW COLUMNS FROM employees LIKE 'linux_password_hash'")
            if not cur.fetchone():
                cur.execute("ALTER TABLE employees ADD COLUMN linux_password_hash VARCHAR(255) NULL")
        self.conn.commit()

    def fetch_all_employees(self) -> List[Dict[str, Any]]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM employees ORDER BY id ASC")
            return list(cur.fetchall())

    def set_workspace_id(self, emp_id: int, workspace_id: str) -> None:
        with self.conn.cursor() as cur:
            cur.execute("UPDATE employees SET workspace_id=%s WHERE id=%s", (workspace_id, emp_id))
        self.conn.commit()

    def set_provisioned_email(self, emp_id: int, email: str) -> None:
        with self.conn.cursor() as cur:
            cur.execute("UPDATE employees SET provisioned_email=%s WHERE id=%s", (email, emp_id))
        self.conn.commit()

    def set_provisioned_role(self, emp_id: int, role: str) -> None:
        with self.conn.cursor() as cur:
            cur.execute("UPDATE employees SET provisioned_role=%s WHERE id=%s", (role, emp_id))
        self.conn.commit()

    def clear_pending_cleanup(self, emp_id: int) -> None:
        with self.conn.cursor() as cur:
            cur.execute("UPDATE employees SET pending_cleanup_emails=NULL WHERE id=%s", (emp_id,))
        self.conn.commit()

    def anonymize_hard_leaver(self, emp_id: int) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE employees SET name=%s, email=%s, private_email=NULL, password_hash=NULL, linux_password_hash=NULL, "
                "provisioned_email=NULL, provisioned_role=NULL, pending_cleanup_emails=NULL WHERE id=%s",
                ("Anonymized Former Employee", f"purged-{emp_id}@anonymized.local", emp_id),
            )
        self.conn.commit()

    def update_employee_status(
        self, emp_id: int, status: str, clear_workspace: bool = False, set_offboarded_at: bool = False
    ) -> None:
        with self.conn.cursor() as cur:
            if clear_workspace and set_offboarded_at:
                cur.execute(
                    "UPDATE employees SET status=%s, workspace_id=NULL, offboarded_at=UTC_TIMESTAMP() WHERE id=%s",
                    (status, emp_id),
                )
            else:
                cur.execute("UPDATE employees SET status=%s WHERE id=%s", (status, emp_id))
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


# ==============================================================================
# IAM ADAPTERS (Local JSON Mock for offline testing | Live AWS IAM via boto3)
# ==============================================================================

class LocalMockIAM:
    def __init__(self, state_path: Path, iam_path: str):
        self.state_path = state_path
        self.iam_path = iam_path
        if state_path.exists():
            self.state = json.loads(state_path.read_text(encoding="utf-8"))
        else:
            self.state = {"users": {}}
            self._save()

    def _save(self) -> None:
        self.state_path.write_text(json.dumps(self.state, indent=2), encoding="utf-8")

    def seed_demo_iam(self) -> None:
        self.state["users"].setdefault(
            "sanne.devries@innovatech.nl",
            {"groups": ["ino-all-employees", "ino-platform-engineering"], "access_keys": {"AKIAMOCK002": "Active"}},
        )
        self.state["users"].setdefault(
            "bram.jansen@innovatech.nl",
            {"groups": ["ino-all-employees", "ino-support"], "access_keys": {"AKIAMOCK003": "Active"}},
        )
        self.state["users"].setdefault(
            "lisa.vermeer@innovatech.nl",
            {"groups": [], "access_keys": {"AKIAMOCK004": "Inactive"}},
        )
        self._save()

    def user_exists(self, username: str) -> bool:
        return username in self.state["users"]

    def create_user(self, username: str) -> None:
        self.state["users"][username] = {"groups": [], "access_keys": {}}
        self._save()

    def get_user_groups(self, username: str) -> Set[str]:
        return set(self.state["users"].get(username, {}).get("groups", []))

    def add_user_to_group(self, username: str, group_name: str) -> None:
        groups = set(self.state["users"][username]["groups"])
        groups.add(group_name)
        self.state["users"][username]["groups"] = sorted(groups)
        self._save()

    def remove_user_from_group(self, username: str, group_name: str) -> None:
        groups = set(self.state["users"][username]["groups"])
        groups.discard(group_name)
        self.state["users"][username]["groups"] = sorted(groups)
        self._save()

    def deactivate_access_keys(self, username: str) -> List[str]:
        deactivated = []
        keys = self.state["users"].get(username, {}).get("access_keys", {})
        for key_id, status in list(keys.items()):
            if status == "Active":
                keys[key_id] = "Inactive"
                deactivated.append(key_id)
        if deactivated:
            self._save()
        return deactivated

    def delete_user_completely(self, username: str) -> None:
        self.state["users"].pop(username, None)
        self._save()


class AWSLiveIAM:
    def __init__(self, iam_path: str):
        import boto3
        from botocore.exceptions import ClientError

        self.iam = boto3.client("iam")
        self.ClientError = ClientError
        self.iam_path = iam_path

    def user_exists(self, username: str) -> bool:
        try:
            self.iam.get_user(UserName=username)
            return True
        except self.ClientError as err:
            if err.response["Error"]["Code"] == "NoSuchEntity":
                return False
            raise

    def create_user(self, username: str) -> None:
        self.iam.create_user(
            Path=self.iam_path,
            UserName=username,
            Tags=[
                {"Key": "Project", "Value": "CS3-Innovatech"},
                {"Key": "ManagedBy", "Value": "LifecycleScript"},
            ],
        )

    def get_user_groups(self, username: str) -> Set[str]:
        resp = self.iam.list_groups_for_user(UserName=username)
        return {g["GroupName"] for g in resp.get("Groups", [])}

    def add_user_to_group(self, username: str, group_name: str) -> None:
        self.iam.add_user_to_group(GroupName=group_name, UserName=username)

    def remove_user_from_group(self, username: str, group_name: str) -> None:
        self.iam.remove_user_from_group(GroupName=group_name, UserName=username)

    def deactivate_access_keys(self, username: str) -> List[str]:
        deactivated = []
        keys = self.iam.list_access_keys(UserName=username).get("AccessKeyMetadata", [])
        for k in keys:
            if k["Status"] == "Active":
                self.iam.update_access_key(UserName=username, AccessKeyId=k["AccessKeyId"], Status="Inactive")
                deactivated.append(k["AccessKeyId"])
        return deactivated

    def delete_user_completely(self, username: str) -> None:
        for grp in self.get_user_groups(username):
            self.remove_user_from_group(username, grp)
        for k in self.iam.list_access_keys(UserName=username).get("AccessKeyMetadata", []):
            self.iam.delete_access_key(UserName=username, AccessKeyId=k["AccessKeyId"])
        try:
            self.iam.delete_login_profile(UserName=username)
        except self.ClientError as err:
            if err.response["Error"]["Code"] != "NoSuchEntity":
                raise
        self.iam.delete_user(UserName=username)


# ==============================================================================
# WORKSPACE MANAGERS (Local Mock | Live Per-Employee Terraform Workspaces)
# ==============================================================================

class LocalWorkspaceManager:
    def __init__(self, state_path: Path):
        self.state_path = state_path
        if state_path.exists():
            self.state = json.loads(state_path.read_text(encoding="utf-8"))
        else:
            self.state = {"workspaces": {}}
            self._save()

    def _save(self) -> None:
        self.state_path.write_text(json.dumps(self.state, indent=2), encoding="utf-8")

    def seed_demo_workspaces(self) -> None:
        self.state["workspaces"].setdefault(
            "sanne-devries",
            {"workspace_id": "i-mock-sanne-devries", "role": "platform-admins", "status": "running"},
        )
        self.state["workspaces"].setdefault(
            "bram-jansen",
            {"workspace_id": "i-mock-bram-jansen", "role": "support", "status": "running"},
        )
        self._save()

    def provision(self, name: str, email: str, role: str) -> str:
        slug = email_to_workspace_slug(email)
        ws_id = f"i-mock-{slug}"
        self.state["workspaces"][slug] = {
            "workspace_id": ws_id,
            "employee_name": name,
            "email": email,
            "role": role,
            "status": "running",
        }
        self._save()
        return ws_id

    def has_workspace(self, slug: str) -> bool:
        return slug in self.state.get("workspaces", {})

    def destroy(self, email: str, role: str) -> None:
        slug = email_to_workspace_slug(email)
        self.state["workspaces"].pop(slug, None)
        self._save()


_CRYPT64_CHARS = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def _to64(v: int, n: int) -> str:
    out = []
    for _ in range(n):
        out.append(_CRYPT64_CHARS[v & 0x3F])
        v >>= 6
    return "".join(out)


def _sha512_crypt(password: str, salt: Optional[str] = None) -> str:
    """Pure-Python glibc-compatible $6$ SHA-512 shadow password hash."""
    if not salt:
        salt = "".join(secrets.choice(_CRYPT64_CHARS) for _ in range(16))
    pw_b = password.encode("utf-8")
    salt_b = salt[:16].encode("ascii")

    ctx = hashlib.sha512(pw_b + salt_b)
    alt = hashlib.sha512(pw_b + salt_b + pw_b).digest()
    for i in range(len(pw_b) // 64):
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
    p_digest = p_ctx.digest()
    p_seq = (p_digest * (len(pw_b) // 64 + 1))[: len(pw_b)]

    s_ctx = hashlib.sha512()
    for _ in range(16 + dp_raw[0]):
        s_ctx.update(salt_b)
    s_digest = s_ctx.digest()
    s_seq = (s_digest * (len(salt_b) // 64 + 1))[: len(salt_b)]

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
    encoded += _to64((c[63] << 0), 2)
    return f"$6${salt[:16]}${encoded}"


def _hash_linux_password(raw_pw: str) -> str:
    """Hash Linux shadow password cleanly without falling back to shared secrets."""
    if not raw_pw:
        return "!"
    try:
        import crypt
        return crypt.crypt(raw_pw, crypt.mksalt(crypt.METHOD_SHA512))
    except Exception:
        pass
    try:
        proc = subprocess.run(
            ["openssl", "passwd", "-6", "-stdin"],
            input=raw_pw,
            capture_output=True,
            text=True,
            check=True,
        )
        if proc.stdout.strip().startswith("$6$"):
            return proc.stdout.strip()
    except Exception:
        pass
    return _sha512_crypt(raw_pw)


class TerraformWorkspaceManager:
    """Runs isolated per-employee Terraform workspaces inside scripts/workspaces/."""

    def __init__(self, tf_dir: Path):
        self.tf_dir = tf_dir
        self.subnet_id = os.environ["WORKSPACE_SUBNET_ID"]
        self.sg_id = os.environ["WORKSPACE_SG_ID"]
        self.instance_profile = os.environ["WORKSPACE_INSTANCE_PROFILE"]
        self.region = os.environ.get("AWS_REGION", "eu-central-1")
        self._initialized = False

    def _ensure_init(self) -> None:
        if not self._initialized:
            self._run_tf(["init", "-input=false", "-no-color"])
            self._initialized = True

    def _run_tf(self, args: List[str]) -> str:
        try:
            result = subprocess.run(
                ["terraform", *args],
                cwd=str(self.tf_dir),
                capture_output=True,
                text=True,
                check=True,
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or exc.stdout or str(exc)).strip()
            raise RuntimeError(f"terraform {args[0]} failed (rc={exc.returncode}): {detail[-700:]}") from exc

    def wait_until_hardened(self, instance_id: str, timeout_s: int = 420) -> Dict[str, Any]:
        """Poll workspace via AWS SSM until Ansible baseline (UFW, xRDP, ready marker) passes."""
        if os.environ.get("SKIP_WORKSPACE_WAIT") == "1":
            return {"status": "skipped_wait", "instance_id": instance_id}
        import boto3
        ssm = boto3.client("ssm", region_name=self.region)
        deadline = time.time() + timeout_s
        verify_cmd = (
            "test -f /var/lib/innovatech-workspace-ready.json && "
            "ufw status | grep -q 'Status: active' && "
            "systemctl is-active --quiet xrdp && "
            "cat /var/lib/innovatech-workspace-ready.json"
        )
        while time.time() < deadline:
            info = ssm.describe_instance_information(
                Filters=[{"Key": "InstanceIds", "Values": [instance_id]}]
            ).get("InstanceInformationList", [])
            if info and info[0].get("PingStatus") == "Online":
                cmd = ssm.send_command(
                    InstanceIds=[instance_id],
                    DocumentName="AWS-RunShellScript",
                    Parameters={"commands": [verify_cmd]},
                )
                cmd_id = cmd["Command"]["CommandId"]
                for _ in range(10):
                    time.sleep(3)
                    inv = ssm.get_command_invocation(CommandId=cmd_id, InstanceId=instance_id)
                    st = inv.get("Status")
                    if st == "Success":
                        raw = (inv.get("StandardOutputContent") or "{}").strip().splitlines()[-1]
                        try:
                            return json.loads(raw)
                        except Exception:
                            return {"status": "ready", "instance_id": instance_id}
                    if st in ("Failed", "Cancelled", "TimedOut"):
                        break
            time.sleep(15)
        raise RuntimeError(
            f"Workspace {instance_id} did not pass baseline verification (ufw/xrdp/ready marker) within {timeout_s}s"
        )

    def _delete_workspace_rdp_secret(self, slug: str) -> None:
        try:
            import boto3
            ssm = boto3.client("ssm", region_name=self.region)
            ssm.delete_parameter(Name=f"/innovatech/cs3/workspaces/{slug}/rdp_password")
        except Exception:
            pass

    def has_workspace(self, slug: str) -> bool:
        self._ensure_init()
        out = self._run_tf(["workspace", "list"])
        names = {line.lstrip("* ").strip() for line in out.splitlines() if line.strip()}
        return slug in names

    def _var_args(self, name: str, email: str, role: str, linux_pw_hash: str = "!") -> List[str]:
        pw_hash = linux_pw_hash if linux_pw_hash and linux_pw_hash.startswith("$6$") else "!"
        return [
            f"-var=employee_name={name}",
            f"-var=employee_email={email}",
            f"-var=employee_role={role}",
            f"-var=subnet_id={self.subnet_id}",
            f"-var=workspace_sg_id={self.sg_id}",
            f"-var=workspace_instance_profile={self.instance_profile}",
            f"-var=workspace_password_hash={pw_hash}",
        ]

    def provision(self, name: str, email: str, role: str, linux_pw_hash: str = "") -> str:
        self._ensure_init()
        slug = email_to_workspace_slug(email)
        if not (linux_pw_hash and linux_pw_hash.startswith("$6$")):
            # Fallback only for legacy rows created without linux_password_hash (never DB_PASSWORD)
            fallback_pw = os.environ.get("WORKSPACE_RDP_PASSWORD") or secrets.token_urlsafe(12)
            linux_pw_hash = _hash_linux_password(fallback_pw)
        self._run_tf(["workspace", "select", "-or-create", slug])
        self._run_tf(["apply", "-auto-approve", "-input=false", *self._var_args(name, email, role, linux_pw_hash)])
        return self._run_tf(["output", "-raw", "workspace_instance_id"])

    def destroy(self, name: str, email: str, role: str) -> None:
        self._ensure_init()
        slug = email_to_workspace_slug(email)
        self._run_tf(["workspace", "select", "-or-create", slug])
        self._run_tf(["destroy", "-auto-approve", "-input=false", *self._var_args(name, email, role)])
        self._run_tf(["workspace", "select", "default"])
        self._run_tf(["workspace", "delete", slug])
        self._delete_workspace_rdp_secret(slug)


# ==============================================================================
# CORE RECONCILIATION ENGINE (JOINER / MOVER / SOFT LEAVER / HARD LEAVER)
# ==============================================================================

def parse_timestamp(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(str(val), fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def reconcile(
    db: Any,
    iam: Any,
    ws_manager: Optional[Any],
    matrix: Dict[str, Any],
    audit: AuditLogger,
    dry_run: bool,
) -> None:
    role_map: Dict[str, List[str]] = matrix["roles"]
    retention_days: int = matrix.get("gdpr_retention_days", 30)
    employees = db.fetch_all_employees()

    for emp in employees:
        emp_id = emp["id"]
        email = emp.get("email", f"unknown-{emp_id}")
        try:
            _reconcile_employee(db, iam, ws_manager, role_map, retention_days, audit, dry_run, emp)
        except Exception as exc:
            audit.record(
                email,
                "EMPLOYEE_RECONCILE_ERROR",
                {"emp_id": emp_id, "error": str(exc).strip()[:800]},
            )


def _reconcile_employee(
    db: Any,
    iam: Any,
    ws_manager: Optional[Any],
    role_map: Dict[str, List[str]],
    retention_days: int,
    audit: AuditLogger,
    dry_run: bool,
    emp: Dict[str, Any],
) -> None:
    if True:
        emp_id = emp["id"]
        name = emp["name"]
        email = emp["email"]
        username = email_to_iam_username(email)
        role = emp["role"]
        status = emp["status"]

        if role not in role_map:
            audit.record(email, "SKIP_UNKNOWN_ROLE", {"role": role}, is_mutation=False)
            return

        # --- CLEANUP STALE IDENTITIES FROM PRIOR EMAIL RENAMES ---
        raw_pending = emp.get("pending_cleanup_emails")
        if raw_pending:
            try:
                stale_list = json.loads(raw_pending)
            except Exception:
                stale_list = []
            for stale_email in stale_list:
                stale_email = str(stale_email).strip().lower()
                if not stale_email or stale_email == email:
                    continue
                stale_user = email_to_iam_username(stale_email)
                stale_slug = email_to_workspace_slug(stale_email)
                if iam.user_exists(stale_user):
                    if not dry_run:
                        iam.delete_user_completely(stale_user)
                    audit.record(
                        email,
                        "CLEANUP_STALE_IAM_USER",
                        {"stale_email": stale_email, "stale_username": stale_user, "reason": "work_email_changed"},
                    )
                if ws_manager and ws_manager.has_workspace(stale_slug):
                    if not dry_run:
                        if isinstance(ws_manager, TerraformWorkspaceManager):
                            ws_manager.destroy(name=name, email=stale_email, role=role)
                        else:
                            ws_manager.destroy(email=stale_email, role=role)
                    audit.record(
                        email,
                        "CLEANUP_STALE_WORKSPACE",
                        {"stale_email": stale_email, "stale_slug": stale_slug, "reason": "work_email_changed"},
                    )
            if not dry_run and stale_list:
                db.clear_pending_cleanup(emp_id)

        desired_groups = set(role_map[role])

        # --- FLOW 1 & 2: JOINER (nieuw) & MOVER (actief) ---
        if status in ("nieuw", "actief"):
            exists = iam.user_exists(username)
            if not exists:
                if not dry_run:
                    iam.create_user(username)
                audit.record(email, "CREATE_IAM_USER", {"username": username, "role": role})

            current_groups = iam.get_user_groups(username) if (exists or not dry_run) else set()

            for grp in sorted(desired_groups - current_groups):
                if not dry_run:
                    iam.add_user_to_group(username, grp)
                audit.record(email, "ADD_TO_IAM_GROUP", {"group": grp, "role": role})

            for grp in sorted(current_groups - desired_groups):
                if not dry_run:
                    iam.remove_user_from_group(username, grp)
                audit.record(email, "REMOVE_FROM_IAM_GROUP", {"group": grp, "reason": "role_change_mover"})

            # Provision digital workspace if missing, OR re-provision if role changed on active workspace (Mover)
            if ws_manager and not emp.get("workspace_id"):
                if dry_run:
                    planned_slug = email_to_workspace_slug(email)
                    audit.record(email, "PROVISION_WORKSPACE", {"workspace_slug": planned_slug, "role": role})
                else:
                    if isinstance(ws_manager, TerraformWorkspaceManager):
                        ws_id = ws_manager.provision(
                            name=name, email=email, role=role, linux_pw_hash=emp.get("linux_password_hash") or ""
                        )
                    else:
                        ws_id = ws_manager.provision(name=name, email=email, role=role)
                    db.set_workspace_id(emp_id, ws_id)
                    db.set_provisioned_role(emp_id, role)
                    audit.record(email, "PROVISION_WORKSPACE", {"workspace_id": ws_id, "role": role})
                    if isinstance(ws_manager, TerraformWorkspaceManager):
                        marker = ws_manager.wait_until_hardened(ws_id)
                        audit.record(email, "WORKSPACE_BASELINE_VERIFIED", {"workspace_id": ws_id, **marker}, is_mutation=False)
            elif ws_manager and emp.get("workspace_id") and status == "nieuw" and not dry_run:
                # Re-verify hardening if a prior provisioning attempt timed out before marking actief
                if isinstance(ws_manager, TerraformWorkspaceManager):
                    marker = ws_manager.wait_until_hardened(emp["workspace_id"])
                    audit.record(email, "WORKSPACE_BASELINE_VERIFIED", {"workspace_id": emp["workspace_id"], **marker}, is_mutation=False)
            elif (
                ws_manager
                and emp.get("workspace_id")
                and emp.get("provisioned_role")
                and emp["provisioned_role"] != role
            ):
                if dry_run:
                    audit.record(
                        email,
                        "REPROVISION_WORKSPACE_ROLE_CHANGE",
                        {"from_role": emp["provisioned_role"], "to_role": role, "workspace_id": emp["workspace_id"]},
                    )
                else:
                    if isinstance(ws_manager, TerraformWorkspaceManager):
                        ws_manager.destroy(name=name, email=email, role=emp["provisioned_role"])
                        ws_id = ws_manager.provision(
                            name=name, email=email, role=role, linux_pw_hash=emp.get("linux_password_hash") or ""
                        )
                    else:
                        ws_manager.destroy(email=email, role=emp["provisioned_role"])
                        ws_id = ws_manager.provision(name=name, email=email, role=role)
                    db.set_workspace_id(emp_id, ws_id)
                    db.set_provisioned_role(emp_id, role)
                    audit.record(
                        email,
                        "REPROVISION_WORKSPACE_ROLE_CHANGE",
                        {"from_role": emp["provisioned_role"], "to_role": role, "workspace_id": ws_id},
                    )
                    if isinstance(ws_manager, TerraformWorkspaceManager):
                        marker = ws_manager.wait_until_hardened(ws_id)
                        audit.record(email, "WORKSPACE_BASELINE_VERIFIED", {"workspace_id": ws_id, **marker}, is_mutation=False)

            if not dry_run:
                if emp.get("provisioned_email") != email:
                    db.set_provisioned_email(emp_id, email)
                if emp.get("provisioned_role") != role:
                    db.set_provisioned_role(emp_id, role)

            if status == "nieuw":
                if not dry_run:
                    db.update_employee_status(emp_id, "actief")
                audit.record(email, "UPDATE_DB_STATUS", {"from": "nieuw", "to": "actief"})

        # --- FLOW 3: SOFT LEAVER (vertrekt -> uit_dienst) ---
        elif status == "vertrekt":
            if iam.user_exists(username):
                for grp in sorted(iam.get_user_groups(username)):
                    if not dry_run:
                        iam.remove_user_from_group(username, grp)
                    audit.record(email, "REVOKE_IAM_GROUP", {"group": grp, "reason": "soft_offboard"})

                if dry_run:
                    audit.record(email, "DEACTIVATE_ACCESS_KEYS", {"reason": "soft_offboard"})
                else:
                    deactivated = iam.deactivate_access_keys(username)
                    if deactivated:
                        audit.record(email, "DEACTIVATE_ACCESS_KEYS", {"keys": deactivated})

            if emp.get("workspace_id"):
                if ws_manager and not dry_run:
                    if isinstance(ws_manager, TerraformWorkspaceManager):
                        ws_manager.destroy(name=name, email=email, role=role)
                    else:
                        ws_manager.destroy(email=email, role=role)
                audit.record(
                    email,
                    "DESTROY_WORKSPACE" if ws_manager else "TRIGGER_WORKSPACE_DESTROY",
                    {"workspace_id": emp["workspace_id"], "reason": "soft_offboard"},
                )

            if not dry_run:
                db.update_employee_status(emp_id, "uit_dienst", clear_workspace=True, set_offboarded_at=True)
            audit.record(email, "SOFT_OFFBOARD_COMPLETE", {"from": "vertrekt", "to": "uit_dienst"})

        # --- FLOW 4: HARD LEAVER (uit_dienst + >30 days GDPR retention) ---
        elif status == "uit_dienst":
            offboarded_at = parse_timestamp(emp.get("offboarded_at"))
            if offboarded_at and (utc_now() - offboarded_at) >= timedelta(days=retention_days):
                if iam.user_exists(username):
                    if not dry_run:
                        iam.delete_user_completely(username)
                    audit.record(
                        email,
                        "HARD_OFFBOARD_DELETE_IAM_USER",
                        {"offboarded_at": utc_iso(offboarded_at), "retention_days": retention_days},
                    )
                if not str(email).endswith("@anonymized.local"):
                    if not dry_run:
                        db.anonymize_hard_leaver(emp_id)
                    audit.record(
                        email,
                        "HARD_OFFBOARD_ANONYMIZE_RDS",
                        {"emp_id": emp_id, "retention_days": retention_days},
                    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Innovatech CS3 Employee Lifecycle Automation Engine")
    parser.add_argument("--mode", choices=["local", "aws"], default="local", help="Execution backend (default: local)")
    parser.add_argument("--dry-run", action="store_true", help="Simulate all changes without mutating DB, IAM, or workspaces")
    parser.add_argument("--provision-workspaces", action="store_true", help="Automatically provision/destroy employee digital workspaces")
    parser.add_argument("--seed-demo", action="store_true", help="[local mode only] Seed 4 demo employees for testing")
    parser.add_argument("--actor", default=os.environ.get("USER", os.environ.get("USERNAME", "lifecycle-bot")))
    parser.add_argument("--audit-log", default=str(DEFAULT_AUDIT_LOG), help="Path to UTC JSON audit log")
    args = parser.parse_args()

    matrix = json.loads(ROLE_MATRIX_PATH.read_text(encoding="utf-8"))
    audit = AuditLogger(Path(args.audit_log), actor=args.actor, mode=args.mode, dry_run=args.dry_run)

    ws_manager: Optional[Any] = None

    if args.mode == "local":
        db = LocalSQLiteDB(LOCAL_DB_PATH)
        iam = LocalMockIAM(LOCAL_IAM_PATH, matrix["iam_path"])
        if args.provision_workspaces:
            ws_manager = LocalWorkspaceManager(LOCAL_WS_PATH)
        if args.seed_demo:
            db.seed_demo_data()
            iam.seed_demo_iam()
            if ws_manager:
                ws_manager.seed_demo_workspaces()
            audit.record("SYSTEM", "SEED_DEMO_DATA", {"employees": 4}, is_mutation=False)
    else:
        db = RDSMySQLDB()
        iam = AWSLiveIAM(matrix["iam_path"])
        if args.provision_workspaces:
            ws_manager = TerraformWorkspaceManager(WORKSPACES_TF_DIR)

    lock_path = Path("/tmp/innovatech-lifecycle.lock")
    lock_fh = lock_path.open("w", encoding="utf-8")
    try:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        reconcile(db, iam, ws_manager, matrix, audit, dry_run=args.dry_run)
        audit.record("SYSTEM", "SYNC_RUN_SUMMARY", {"total_changes": audit.change_count}, is_mutation=False)
    finally:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        lock_fh.close()
        db.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())