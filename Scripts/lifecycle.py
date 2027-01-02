#!/usr/bin/env python3
"""
Innovatech Solutions (CS3) - Custom Employee Lifecycle Automation Engine
Covers: REQ-NCA-P3-01 (Joiner/Mover/Leaver, Idempotency, Dry-Run, UTC Audit Log)
        REQ-NCA-P3-02 & REQ-NCA-P3-03 (Automated Workspace Provisioning & Teardown)
        REQ-NCA-P3-09 (Strict Group-Based RBAC, Zero Inline User Policies)
"""

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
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
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                offboarded_at TEXT NULL
            )
            """
        )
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
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    offboarded_at DATETIME NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        self.conn.commit()

    def fetch_all_employees(self) -> List[Dict[str, Any]]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM employees ORDER BY id ASC")
            return list(cur.fetchall())

    def set_workspace_id(self, emp_id: int, workspace_id: str) -> None:
        with self.conn.cursor() as cur:
            cur.execute("UPDATE employees SET workspace_id=%s WHERE id=%s", (workspace_id, emp_id))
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

    def destroy(self, email: str, role: str) -> None:
        slug = email_to_workspace_slug(email)
        self.state["workspaces"].pop(slug, None)
        self._save()


class TerraformWorkspaceManager:
    """Runs isolated per-employee Terraform workspaces inside scripts/workspaces/."""

    def __init__(self, tf_dir: Path):
        self.tf_dir = tf_dir
        self.subnet_id = os.environ["WORKSPACE_SUBNET_ID"]
        self.sg_id = os.environ["WORKSPACE_SG_ID"]
        self.instance_profile = os.environ["WORKSPACE_INSTANCE_PROFILE"]
        self._initialized = False

    def _ensure_init(self) -> None:
        if not self._initialized:
            self._run_tf(["init", "-input=false", "-no-color"])
            self._initialized = True

    def _run_tf(self, args: List[str]) -> str:
        result = subprocess.run(
            ["terraform", *args],
            cwd=str(self.tf_dir),
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()

    def _var_args(self, name: str, email: str, role: str) -> List[str]:
        rdp_pw = os.environ.get("WORKSPACE_RDP_PASSWORD") or os.environ.get("DB_PASSWORD", "")
        pw_hash = "!"
        if rdp_pw:
            try:
                import crypt
                pw_hash = crypt.crypt(rdp_pw, crypt.mksalt(crypt.METHOD_SHA512))
            except Exception:
                pw_hash = "!"
        return [
            f"-var=employee_name={name}",
            f"-var=employee_email={email}",
            f"-var=employee_role={role}",
            f"-var=subnet_id={self.subnet_id}",
            f"-var=workspace_sg_id={self.sg_id}",
            f"-var=workspace_instance_profile={self.instance_profile}",
            f"-var=workspace_password_hash={pw_hash}",
        ]

    def provision(self, name: str, email: str, role: str) -> str:
        self._ensure_init()
        slug = email_to_workspace_slug(email)
        self._run_tf(["workspace", "select", "-or-create", slug])
        self._run_tf(["apply", "-auto-approve", "-input=false", *self._var_args(name, email, role)])
        return self._run_tf(["output", "-raw", "workspace_instance_id"])

    def destroy(self, name: str, email: str, role: str) -> None:
        self._ensure_init()
        slug = email_to_workspace_slug(email)
        self._run_tf(["workspace", "select", "-or-create", slug])
        self._run_tf(["destroy", "-auto-approve", "-input=false", *self._var_args(name, email, role)])
        self._run_tf(["workspace", "select", "default"])
        self._run_tf(["workspace", "delete", slug])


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
        name = emp["name"]
        email = emp["email"]
        username = email_to_iam_username(email)
        role = emp["role"]
        status = emp["status"]

        if role not in role_map:
            audit.record(email, "SKIP_UNKNOWN_ROLE", {"role": role}, is_mutation=False)
            continue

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

            # Provision digital workspace if enabled and employee doesn't have one yet
            if ws_manager and not emp.get("workspace_id"):
                if dry_run:
                    planned_slug = email_to_workspace_slug(email)
                    audit.record(email, "PROVISION_WORKSPACE", {"workspace_slug": planned_slug, "role": role})
                else:
                    ws_id = ws_manager.provision(name=name, email=email, role=role)
                    db.set_workspace_id(emp_id, ws_id)
                    audit.record(email, "PROVISION_WORKSPACE", {"workspace_id": ws_id, "role": role})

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

    try:
        reconcile(db, iam, ws_manager, matrix, audit, dry_run=args.dry_run)
        audit.record("SYSTEM", "SYNC_RUN_SUMMARY", {"total_changes": audit.change_count}, is_mutation=False)
    finally:
        db.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())