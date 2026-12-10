import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from colectl.models import JobPlan, RuntimeSpec, WorkflowKind
from colectl.transport import GoogleColabCliTransport, MockColabTransport, resolve_colab_bin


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

    def test_resolve_colab_bin_finds_venv_without_path(self) -> None:
        with patch("colectl.transport.shutil.which", return_value=None):
            resolved = resolve_colab_bin()
            self.assertIsNotNone(resolved)
            self.assertTrue(str(resolved).endswith("colab"))

    def test_check_auth_calls_sessions_subcommand(self) -> None:
        transport = GoogleColabCliTransport(colab_bin="/usr/local/bin/colab")
        with patch("colectl.transport.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout="No active sessions", stderr="")) as mock_run:
            res = transport.check_auth()
        self.assertTrue(res["ok"])
        self.assertTrue(res["authenticated"])
        self.assertEqual(mock_run.call_args[0][0], ["/usr/local/bin/colab", "sessions"])

    def test_run_job_full_session_lifecycle_and_stop_on_failure(self) -> None:
        transport = GoogleColabCliTransport(colab_bin="/usr/local/bin/colab")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"
            inp_file = Path(tmp) / "scene.glb"
            inp_file.write_bytes(b"glb")
            plan = JobPlan(
                job_id="blender3d-abc123",
                workflow=WorkflowKind.BLENDER3D,
                input_paths=[str(inp_file)],
                output_dir=str(out_dir),
            )
            calls: list[list[str]] = []

            def fake_run(cmd, **kwargs):
                calls.append(cmd)
                sub = cmd[1]
                if sub == "exec":
                    payload = {"ok": True, "outputs": ["/content/cole_job/blender3d-abc123/out/plate_01.png"]}
                    return SimpleNamespace(returncode=0, stdout=f"COLE_RESULT_JSON:{json.dumps(payload)}\n", stderr="")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch("colectl.transport.subprocess.run", side_effect=fake_run):
                res = transport.run_job(plan, Path("colectl/payloads/blender_photoreal.py"))

            self.assertTrue(res["ok"])
            self.assertEqual(res["outputs"], [str(out_dir / "plate_01.png")])
            self.assertEqual([c[1] for c in calls], ["new", "upload", "upload", "exec", "download", "stop"])

            # Verify `stop` still runs when `exec` fails
            calls.clear()

            def fake_fail_exec(cmd, **kwargs):
                calls.append(cmd)
                if cmd[1] == "exec":
                    return SimpleNamespace(returncode=1, stdout="", stderr="CUDA OOM")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch("colectl.transport.subprocess.run", side_effect=fake_fail_exec):
                res_fail = transport.run_job(plan, Path("colectl/payloads/blender_photoreal.py"))

            self.assertFalse(res_fail["ok"])
            self.assertEqual(res_fail["code"], "COLAB_RUN_FAILED")
            self.assertEqual(calls[-1][1], "stop")


if __name__ == "__main__":
    unittest.main()
