import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from colectl.cli import main


class TestRunnerAndCli(unittest.TestCase):
    def _run_cli(self, args: list[str], data_dir: Path) -> tuple[int, dict]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--data-dir", str(data_dir), "--json", *args])
        raw = buf.getvalue().strip()
        payload = json.loads(raw) if raw else {}
        return code, payload

    def test_doctor_and_inbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            code, res = self._run_cli(["doctor"], data_dir)
            self.assertEqual(code, 0)
            self.assertTrue(res["ok"])
            self.assertTrue(res["data"]["zero_cost_enforced"])
            self.assertTrue(res["data"]["colab_cli"])

            code2, res2 = self._run_cli(["inbox", "list"], data_dir)
            self.assertEqual(code2, 0)
            self.assertIn("upscale", res2["data"]["inbox"])

    def test_all_workflows_mock_apply_and_cost_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            sample = data_dir / "sample.bin"
            sample.write_bytes(b"hello")

            # Negative ZeroCostGuard test: A100 must exit 2 with COST_POLICY_BLOCKED
            code_bad, res_bad = self._run_cli(
                ["upscale", "--mock", "--gpu", "A100", "--input", str(sample), "--apply"],
                data_dir,
            )
            self.assertEqual(code_bad, 2)
            self.assertFalse(res_bad["ok"])
            self.assertEqual(res_bad["code"], "COST_POLICY_BLOCKED")

            # gpu-test
            code_g, res_g = self._run_cli(["gpu-test", "--mock", "--apply"], data_dir)
            self.assertEqual(code_g, 0)
            self.assertTrue(res_g["ok"])

            # All 6 workflows
            for wf in ("upscale", "voice", "shorts", "invoices", "video_edit", "blender3d"):
                code_w, res_w = self._run_cli(
                    [wf, "--mock", "--input", str(sample), "--apply"],
                    data_dir,
                )
                self.assertEqual(code_w, 0, f"{wf} failed: {res_w}")
                self.assertTrue(res_w["ok"])
                self.assertEqual(res_w["data"]["status"], "completed")
                self.assertTrue(len(res_w["data"]["outputs"]) >= 1)

            # Verify jobs list
            code_j, res_j = self._run_cli(["jobs", "list"], data_dir)
            self.assertEqual(code_j, 0)
            self.assertGreaterEqual(len(res_j["data"]["jobs"]), 7)


if __name__ == "__main__":
    unittest.main()
