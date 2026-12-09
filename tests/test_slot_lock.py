import stat
import tempfile
import time
import unittest
from pathlib import Path

from colectl.db import ColeDatabase
from colectl.slot_lock import SlotBusyError, SlotLockManager


class TestSlotLock(unittest.TestCase):
    def test_exclusive_acquire_and_release(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "cole.db"
            db = ColeDatabase(db_path)
            self.assertEqual(stat.S_IMODE(db_path.stat().st_mode), 0o600)
            mgr = SlotLockManager(db, max_slots=1, default_ttl=60)

            lease = mgr.acquire("job-1")
            self.assertEqual(lease.job_id, "job-1")
            self.assertEqual(mgr.status()["active_count"], 1)

            with self.assertRaises(SlotBusyError):
                mgr.acquire("job-2")

            self.assertTrue(mgr.release("job-1"))
            self.assertEqual(mgr.status()["active_count"], 0)

            lease2 = mgr.acquire("job-2")
            self.assertEqual(lease2.job_id, "job-2")
            db.close()

    def test_reap_stale_leases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = ColeDatabase(Path(tmp) / "cole.db")
            mgr = SlotLockManager(db, max_slots=1, default_ttl=1)
            mgr.acquire("job-stale", ttl_seconds=1)
            reaped = mgr.reap_stale(now=time.time() + 10)
            self.assertEqual(reaped, 1)
            self.assertEqual(mgr.status()["active_count"], 0)
            db.close()


if __name__ == "__main__":
    unittest.main()
