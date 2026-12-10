import ast
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PAYLOADS_DIR = Path(__file__).resolve().parent.parent / "colectl" / "payloads"
EXPECTED_PAYLOADS = (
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
    def test_common_colab_removed(self) -> None:
        self.assertFalse(
            (PAYLOADS_DIR / "common_colab.py").exists(),
            "common_colab.py should be removed once all payloads are self-contained",
        )

    def test_all_payloads_exist_parse_and_have_no_paid_keys(self) -> None:
        for name in EXPECTED_PAYLOADS:
            path = PAYLOADS_DIR / name
            self.assertTrue(path.exists(), f"Missing payload: {path}")
            src = path.read_text(encoding="utf-8")
            ast.parse(src, filename=str(path))
            for key in FORBIDDEN_PAID_KEYS:
                self.assertNotIn(key, src, f"Forbidden paid key {key} in {name}")

    def test_payloads_have_no_local_sibling_imports(self) -> None:
        for name in EXPECTED_PAYLOADS:
            path = PAYLOADS_DIR / name
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(
                            alias.name == "common_colab"
                            or alias.name.startswith("common_colab.")
                            or alias.name == "colectl"
                            or alias.name.startswith("colectl."),
                            f"Forbidden local import '{alias.name}' in {name}",
                        )
                elif isinstance(node, ast.ImportFrom):
                    self.assertEqual(node.level, 0, f"Forbidden relative import in {name}")
                    mod = node.module or ""
                    self.assertFalse(
                        mod == "common_colab"
                        or mod.startswith("common_colab.")
                        or mod == "colectl"
                        or mod.startswith("colectl."),
                        f"Forbidden local import '{mod}' in {name}",
                    )

    def test_executable_payloads_support_help(self) -> None:
        for name in EXPECTED_PAYLOADS:
            path = PAYLOADS_DIR / name
            with tempfile.TemporaryDirectory() as tmpdir:
                isolated_path = Path(tmpdir) / name
                shutil.copy2(path, isolated_path)
                proc = subprocess.run(
                    [sys.executable, "-I", str(isolated_path), "--help"],
                    cwd=tmpdir,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(proc.returncode, 0, f"--help failed for {name}: {proc.stderr}")
                for flag in ("--input", "--output-dir", "--params-json"):
                    self.assertIn(flag, proc.stdout, f"Missing {flag} in --help output for {name}")

    def test_blender_payload_script_enforces_oidn_agx_and_formats(self) -> None:
        from colectl.payloads import blender_photoreal

        script = blender_photoreal.build_blender_render_script(
            {
                "output_dir": "/tmp/out",
                "inputs": ["/tmp/model.glb"],
                "plate_width": 1920,
                "plate_height": 1080,
                "plate_samples": 64,
                "turntable": True,
                "turntable_width": 1280,
                "turntable_height": 720,
                "turntable_fps": 24,
                "turntable_frames": 72,
                "turntable_samples": 32,
            }
        )
        self.assertIn("CYCLES", script)
        self.assertIn("OPENIMAGEDENOISE", script)
        self.assertIn("AgX", script)
        self.assertNotIn('denoiser = "OPTIX"', script)
        for ext in (".blend", ".glb", ".obj", ".fbx", ".stl"):
            self.assertIn(ext, script)


if __name__ == "__main__":
    unittest.main()
