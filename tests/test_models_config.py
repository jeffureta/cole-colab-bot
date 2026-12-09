import stat
import tempfile
import unittest
from pathlib import Path

from colectl.config import ColeConfig, load_config, save_config
from colectl.models import JobPlan, JobStatus, RuntimeSpec, WorkflowKind


class TestModelsAndConfig(unittest.TestCase):
    def test_workflow_kind_values(self) -> None:
        self.assertEqual(WorkflowKind.UPSCALE.value, "upscale")
        self.assertEqual(WorkflowKind.VOICE.value, "voice")
        self.assertEqual(WorkflowKind.SHORTS.value, "shorts")
        self.assertEqual(WorkflowKind.INVOICES.value, "invoices")
        self.assertEqual(WorkflowKind.VIDEO_EDIT.value, "video_edit")
        self.assertEqual(WorkflowKind.BLENDER3D.value, "blender3d")
        self.assertEqual(WorkflowKind.GPU_TEST.value, "gpu_test")

    def test_default_runtime_spec_and_job_plan(self) -> None:
        spec = RuntimeSpec()
        self.assertEqual(spec.gpu, "T4")
        self.assertTrue(spec.ephemeral)
        self.assertFalse(spec.high_mem)
        plan = JobPlan(
            job_id="job-001",
            workflow=WorkflowKind.UPSCALE,
            input_paths=["/tmp/in.mp4"],
            output_dir="/tmp/out",
        )
        self.assertEqual(plan.status, JobStatus.STAGED)
        self.assertEqual(plan.runtime_spec.gpu, "T4")

    def test_config_save_and_load_with_0600_perms(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg = ColeConfig()
            self.assertEqual(cfg.gpu_tier, "T4")
            self.assertFalse(cfg.allow_paid_tiers)
            self.assertFalse(cfg.allow_paid_apis)
            self.assertEqual(cfg.max_concurrent_slots, 1)
            self.assertTrue(cfg.auto_shred_invoice_staging)
            save_config(cfg_path, cfg)
            mode = stat.S_IMODE(cfg_path.stat().st_mode)
            self.assertEqual(mode, 0o600)
            loaded = load_config(cfg_path)
            self.assertEqual(loaded, cfg)


if __name__ == "__main__":
    unittest.main()
