import tempfile
import unittest
from pathlib import Path

from colectl.models import JobPlan, RuntimeSpec, WorkflowKind
from colectl.transport import GoogleColabCliTransport, MockColabTransport


class TestTransport(unittest.TestCase):
    def test_mock_transport_creates_outputs_for_all_workflows(self) -> None:
        mock = MockColabTransport()
        self.assertTrue(mock.check_auth()["authenticated"])
        with tempfile.TemporaryDirectory() as tmp:
            for wf in WorkflowKind:
                out_dir = Path(tmp) / wf.value
                out_dir.mkdir(parents=True, exist_ok=True)
                plan = JobPlan(
                    job_id=f"job-{wf.value}",
                    workflow=wf,
                    input_paths=["sample.in"],
                    output_dir=str(out_dir),
                )
                res = mock.run_job(plan, Path("payload.py"))
                self.assertTrue(res["ok"], f"{wf} failed: {res}")
                self.assertTrue(len(res["outputs"]) >= 1)
                for p in res["outputs"]:
                    self.assertTrue(Path(p).exists(), f"Missing mock output: {p}")

    def test_google_colab_cli_arg_builder_enforces_t4_and_ephemeral(self) -> None:
        transport = GoogleColabCliTransport(colab_bin="/usr/local/bin/colab")
        plan = JobPlan(
            job_id="inv-1",
            workflow=WorkflowKind.INVOICES,
            input_paths=["/tmp/inv.pdf"],
            output_dir="/tmp/out",
            runtime_spec=RuntimeSpec(gpu="T4", ephemeral=True, high_mem=False),
        )
        cmd = transport.build_run_command(plan, Path("/tmp/private_invoices.py"))
        self.assertIn("--gpu", cmd)
        self.assertIn("T4", cmd)
        self.assertNotIn("--high-mem", cmd)
        self.assertNotIn("--keep", cmd)


if __name__ == "__main__":
    unittest.main()
