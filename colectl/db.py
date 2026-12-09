import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from colectl.models import JobPlan, JobStatus, RuntimeSpec, WorkflowKind

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    workflow TEXT NOT NULL,
    input_paths_json TEXT NOT NULL,
    output_dir TEXT NOT NULL,
    gpu TEXT NOT NULL,
    ephemeral INTEGER NOT NULL,
    high_mem INTEGER NOT NULL,
    timeout_seconds INTEGER NOT NULL,
    params_json TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS slot_leases (
    slot_id INTEGER PRIMARY KEY,
    job_id TEXT NOT NULL UNIQUE,
    pid INTEGER NOT NULL,
    acquired_at REAL NOT NULL,
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""


class ColeDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.executescript(SCHEMA_SQL)
        os.chmod(self.db_path, 0o600)

    def close(self) -> None:
        self.conn.close()

    def save_job(self, plan: JobPlan, error: str | None = None) -> None:
        now = time.time()
        self.conn.execute(
            """
            INSERT INTO jobs (
                job_id, workflow, input_paths_json, output_dir,
                gpu, ephemeral, high_mem, timeout_seconds,
                params_json, status, error, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id) DO UPDATE SET
                status=excluded.status,
                error=excluded.error,
                updated_at=excluded.updated_at
            """,
            (
                plan.job_id,
                plan.workflow.value,
                json.dumps(plan.input_paths),
                plan.output_dir,
                plan.runtime_spec.gpu,
                int(plan.runtime_spec.ephemeral),
                int(plan.runtime_spec.high_mem),
                plan.runtime_spec.timeout_seconds,
                json.dumps(plan.params),
                plan.status.value,
                error,
                now,
                now,
            ),
        )

    def get_job(self, job_id: str) -> JobPlan | None:
        row = self.conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        return JobPlan(
            job_id=row["job_id"],
            workflow=WorkflowKind(row["workflow"]),
            input_paths=json.loads(row["input_paths_json"]),
            output_dir=row["output_dir"],
            runtime_spec=RuntimeSpec(
                gpu=row["gpu"],
                ephemeral=bool(row["ephemeral"]),
                high_mem=bool(row["high_mem"]),
                timeout_seconds=int(row["timeout_seconds"]),
            ),
            params=json.loads(row["params_json"]),
            status=JobStatus(row["status"]),
        )

    def list_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT job_id, workflow, status, gpu, output_dir, error, created_at, updated_at "
            "FROM jobs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def append_audit(self, job_id: str, event_type: str, payload: dict[str, Any]) -> None:
        self.conn.execute(
            "INSERT INTO audit_log (job_id, event_type, payload_json, created_at) VALUES (?, ?, ?, ?)",
            (job_id, event_type, json.dumps(payload), time.time()),
        )

    def get_audit(self, job_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, job_id, event_type, payload_json, created_at "
            "FROM audit_log WHERE job_id = ? ORDER BY id ASC",
            (job_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "job_id": r["job_id"],
                "event_type": r["event_type"],
                "payload": json.loads(r["payload_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
