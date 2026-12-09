import ast
import subprocess
import sys
import unittest
from pathlib import Path

PAYLOADS_DIR = Path(__file__).resolve().parent.parent / "colectl" / "payloads"
EXPECTED_PAYLOADS = (
    "common_colab.py",
    "gpu_speed_test.py",
    "upscale_4k60.py",
    "voice_clone.py",
    "video_to_shorts.py",
    "private_invoices.py",
    "cloud_video_edit.py",
    "blender_photoreal.py",
)
FORBIDDEN_PAID_KEYS = ("OPENAI_API_KEY", "HF_API_KEY", "AUPHONIC_API_KEY")


class TestPayloadContracts(unittest.TestCase):
    def test_all_payloads_exist_parse_and_have_no_paid_keys(self) -> None:
        for name in EXPECTED_PAYLOADS:
            path = PAYLOADS_DIR / name
            self.assertTrue(path.exists(), f"Missing payload: {path}")
            src = path.read_text(encoding="utf-8")
            ast.parse(src, filename=str(path))
            for key in FORBIDDEN_PAID_KEYS:
                self.assertNotIn(key, src, f"Forbidden paid key {key} in {name}")

    def test_executable_payloads_support_help(self) -> None:
        for name in EXPECTED_PAYLOADS:
            if name == "common_colab.py":
                continue
            path = PAYLOADS_DIR / name
            proc = subprocess.run(
                [sys.executable, str(path), "--help"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0, f"--help failed for {name}: {proc.stderr}")


if __name__ == "__main__":
    unittest.main()
