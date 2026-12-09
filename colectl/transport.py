import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Protocol

from colectl.models import JobPlan, WorkflowKind


class ColabTransport(Protocol):
    def check_auth(self) -> dict[str, Any]: ...
    def run_job(self, plan: JobPlan, payload_path: Path) -> dict[str, Any]: ...


class GoogleColabCliTransport:
    def __init__(self, colab_bin: str | None = None) -> None:
        self.colab_bin = colab_bin or shutil.which("colab")

    def _require_bin(self) -> str:
        if not self.colab_bin:
            raise FileNotFoundError("google-colab-cli (`colab`) not found in PATH or .venv/bin.")
        return self.colab_bin

    def check_auth(self) -> dict[str, Any]:
        if not self.colab_bin:
            return {
                "ok": False,
                "authenticated": False,
                "code": "COLAB_CLI_MISSING",
                "error": "google-colab-cli (`colab`) is not installed.",
                "hint": "Install into .venv or run `pip install google-colab-cli`.",
            }
        proc = subprocess.run(
            [self.colab_bin, "auth", "status"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        ok = proc.returncode == 0
        return {
            "ok": ok,
            "authenticated": ok,
            "code": "OK" if ok else "AUTH_REQUIRED",
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "hint": None if ok else "Run `colectl auth login` once in your terminal.",
        }

    def build_run_command(self, plan: JobPlan, payload_path: Path) -> list[str]:
        bin_path = self._require_bin()
        cmd = [
            bin_path,
            "run",
            "--gpu",
            plan.runtime_spec.gpu.upper(),
            str(payload_path),
            "--",
            "--output-dir",
            plan.output_dir,
            "--params-json",
            json.dumps(plan.params),
        ]
        for inp in plan.input_paths:
            cmd.extend(["--input", inp])
        return cmd

    def run_job(self, plan: JobPlan, payload_path: Path) -> dict[str, Any]:
        try:
            cmd = self.build_run_command(plan, payload_path)
        except FileNotFoundError as exc:
            return {
                "ok": False,
                "code": "COLAB_CLI_MISSING",
                "error": str(exc),
                "hint": "Install google-colab-cli or use `--mock` for offline testing.",
                "outputs": [],
            }

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=plan.runtime_spec.timeout_seconds,
        )
        for line in proc.stdout.splitlines():
            if line.startswith("COLE_RESULT_JSON:"):
                parsed = json.loads(line.split("COLE_RESULT_JSON:", 1)[1])
                parsed.setdefault("ok", proc.returncode == 0)
                return parsed

        if proc.returncode != 0:
            return {
                "ok": False,
                "code": "COLAB_RUN_FAILED",
                "error": proc.stderr.strip() or proc.stdout.strip() or f"Exit code {proc.returncode}",
                "hint": "Check `colectl auth status` and free-tier T4 availability.",
                "outputs": [],
            }
        return {"ok": True, "code": "OK", "outputs": [], "stdout": proc.stdout.strip()}


class MockColabTransport:
    """Deterministic zero-network simulator for offline testing and --mock CLI runs."""

    _OUTPUT_MAP: dict[WorkflowKind, tuple[str, ...]] = {
        WorkflowKind.GPU_TEST: ("gpu_benchmark.json",),
        WorkflowKind.UPSCALE: ("output_4k60.mp4",),
        WorkflowKind.VOICE: ("cloned_voice.wav",),
        WorkflowKind.SHORTS: ("short_1.mp4", "short_2.mp4", "short_3.mp4"),
        WorkflowKind.INVOICES: ("invoices_verified.csv", "redaction_summary.json"),
        WorkflowKind.VIDEO_EDIT: ("edited_broadcast.mp4",),
        WorkflowKind.BLENDER3D: (
            "plate_01.png",
            "plate_02.png",
            "plate_03.png",
            "plate_04.png",
            "plate_05.png",
            "plate_06.png",
            "walkthrough_4k60.mp4",
        ),
    }

    def check_auth(self) -> dict[str, Any]:
        return {
            "ok": True,
            "authenticated": True,
            "code": "OK",
            "mode": "mock",
            "account": "mock-free-t4@colab.local",
        }

    def run_job(self, plan: JobPlan, payload_path: Path) -> dict[str, Any]:
        out_dir = Path(plan.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        created: list[str] = []
        for name in self._OUTPUT_MAP[plan.workflow]:
            target = out_dir / name
            if name.endswith(".json"):
                target.write_text(
                    json.dumps(
                        {
                            "mock": True,
                            "workflow": plan.workflow.value,
                            "gpu": "Tesla T4 (15GB)",
                            "estimated_cost_usd": 0.0,
                        },
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                )
            elif name.endswith(".csv"):
                target.write_text("invoice_id,vendor,total,pii_redacted\nINV-001,[REDACTED],125.00,true\n", encoding="utf-8")
            else:
                target.write_bytes(b"COLE_MOCK_ARTIFACT")
            created.append(str(target))

        return {
            "ok": True,
            "code": "OK",
            "mode": "mock",
            "gpu": plan.runtime_spec.gpu,
            "estimated_cost_usd": 0.0,
            "outputs": created,
        }
