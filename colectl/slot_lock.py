import os
import time
from typing import Any

from colectl.db import ColeDatabase
from colectl.models import SlotLease


class SlotBusyError(Exception):
    def __init__(self, message: str = "All free Colab slots are currently busy.") -> None:
        super().__init__(message)
        self.code = "SLOT_BUSY"
        self.hint = "Wait for the active job to finish or run `colectl slots reap`."


class SlotLockManager:
    def __init__(self, db: ColeDatabase, max_slots: int = 1, default_ttl: int = 3600) -> None:
        self.db = db
        self.max_slots = max_slots
        self.default_ttl = default_ttl

    def acquire(self, job_id: str, ttl_seconds: int | None = None) -> SlotLease:
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl
        now = time.time()
        expires_at = now + ttl
        pid = os.getpid()

        self.db.conn.execute("BEGIN IMMEDIATE")
        try:
            self.db.conn.execute("DELETE FROM slot_leases WHERE expires_at <= ?", (now,))
            rows = self.db.conn.execute("SELECT slot_id FROM slot_leases").fetchall()
            used = {int(r["slot_id"]) for r in rows}
            free_slot = next((i for i in range(1, self.max_slots + 1) if i not in used), None)
            if free_slot is None:
                self.db.conn.execute("ROLLBACK")
                raise SlotBusyError()

            self.db.conn.execute(
                "INSERT INTO slot_leases (slot_id, job_id, pid, acquired_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                (free_slot, job_id, pid, now, expires_at),
            )
            self.db.conn.execute("COMMIT")
            return SlotLease(
                slot_id=free_slot,
                job_id=job_id,
                pid=pid,
                acquired_at=now,
                expires_at=expires_at,
            )
        except Exception:
            if self.db.conn.in_transaction:
                self.db.conn.execute("ROLLBACK")
            raise

    def release(self, job_id: str) -> bool:
        cur = self.db.conn.execute("DELETE FROM slot_leases WHERE job_id = ?", (job_id,))
        return cur.rowcount > 0

    def reap_stale(self, now: float | None = None) -> int:
        cutoff = now if now is not None else time.time()
        cur = self.db.conn.execute("DELETE FROM slot_leases WHERE expires_at <= ?", (cutoff,))
        return cur.rowcount

    def status(self) -> dict[str, Any]:
        rows = self.db.conn.execute(
            "SELECT slot_id, job_id, pid, acquired_at, expires_at FROM slot_leases ORDER BY slot_id ASC"
        ).fetchall()
        leases = [dict(r) for r in rows]
        return {
            "max_slots": self.max_slots,
            "active_count": len(leases),
            "leases": leases,
        }
