import stat
import tempfile
import unittest
from pathlib import Path

from colectl.drop_folders import WORKFLOW_INBOXES, DropFolderManager
from colectl.models import WorkflowKind


class TestDropFolders(unittest.TestCase):
    def test_init_folders_and_scan_inbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = DropFolderManager(Path(tmp))
            mgr.init_folders()
            for wf in WORKFLOW_INBOXES:
                wf_dir = Path(tmp) / "inbox" / wf
                self.assertTrue(wf_dir.is_dir())
                self.assertEqual(stat.S_IMODE(wf_dir.stat().st_mode), 0o700)

            sample = Path(tmp) / "inbox" / "upscale" / "clip.mp4"
            sample.write_bytes(b"fake-video")
            scanned = mgr.scan_inbox(WorkflowKind.UPSCALE)
            self.assertEqual(scanned["upscale"], [str(sample)])

    def test_shred_path_overwrites_and_removes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = DropFolderManager(Path(tmp))
            secret = Path(tmp) / "invoice.pdf"
            secret.write_bytes(b"SENSITIVE_PII_DATA")
            self.assertTrue(mgr.shred_path(secret))
            self.assertFalse(secret.exists())
            self.assertFalse(mgr.shred_path(secret))


if __name__ == "__main__":
    unittest.main()
