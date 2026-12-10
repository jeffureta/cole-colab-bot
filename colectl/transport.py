import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Protocol

from colectl.models import JobPlan, WorkflowKind


def resolve_colab_bin(colab_bin: str | None = None) -> str | None:
    """Resolve the `colab` CLI binary from explicit path, PATH, active venv, or repo .venv."""
    if colab_bin:
        return colab_bin
    in_path = shutil.which("colab")
    if in_path:
        return in_path
    candidates = [
        Path(sys.executable).resolve().parent / "colab",
        Path(__file__).resolve().parent.parent / ".venv" / "bin" / "colab",
    ]
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


class ColabTransport(Protocol):
    def check_auth(self) -> dict[str, Any]: ...
    def run_job(self, plan: JobPlan, payload_path: Path) -> dict[str, Any]: ...


class GoogleColabCliTransport:
    def __init__(self, colab_bin: str | None = None) -> None:
        self.colab_bin = resolve_colab_bin(colab_bin)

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
            [self.colab_bin, "sessions"],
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
            bin_path = self._require_bin()
        except FileNotFoundError as exc:
            return {
                "ok": False,
                "code": "COLAB_CLI_MISSING",
                "error": str(exc),
                "hint": "Install google-colab-cli or use `--mock` for offline testing.",
                "outputs": [],
            }

        gpu = plan.runtime_spec.gpu.upper()
        new_cmd = [bin_path, "new"]
        if gpu != "CPU":
            new_cmd.extend(["--gpu", gpu])

        new_proc = subprocess.run(new_cmd, capture_output=True, text=True, timeout=120)
        if new_proc.returncode != 0:
            return {
                "ok": False,
                "code": "COLAB_SESSION_FAILED",
                "error": new_proc.stderr.strip() or new_proc.stdout.strip() or f"Exit code {new_proc.returncode}",
                "hint": "Check `colectl auth status` and free-tier T4 availability.",
                "outputs": [],
            }

        remote_dir = f"/content/cole_job/{plan.job_id}"
        remote_payload = f"{remote_dir}/{payload_path.name}"
        remote_out = f"{remote_dir}/out"

        try:
            up_payload = subprocess.run(
                [bin_path, "upload", str(payload_path), remote_payload],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if up_payload.returncode != 0:
                return {
                    "ok": False,
                    "code": "COLAB_UPLOAD_FAILED",
                    "error": up_payload.stderr.strip() or up_payload.stdout.strip() or "Failed to upload payload.",
                    "outputs": [],
                }

            remote_inputs: list[str] = []
            for inp in plan.input_paths:
                inp_path = Path(inp)
                remote_inp = f"{remote_dir}/inputs/{inp_path.name}"
                up_inp = subprocess.run(
                    [bin_path, "upload", str(inp_path), remote_inp],
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
                if up_inp.returncode != 0:
                    return {
                        "ok": False,
                        "code": "COLAB_UPLOAD_FAILED",
                        "error": up_inp.stderr.strip() or up_inp.stdout.strip() or f"Failed to upload {inp_path.name}.",
                        "outputs": [],
                    }
                remote_inputs.append(remote_inp)

            exec_parts = [
                "python3",
                remote_payload,
                "--output-dir",
                remote_out,
                "--params-json",
                json.dumps(plan.params),
            ]
            for r_inp in remote_inputs:
                exec_parts.extend(["--input", r_inp])

            exec_proc = subprocess.run(
                [bin_path, "exec", " ".join(exec_parts)],
                capture_output=True,
                text=True,
                timeout=plan.runtime_spec.timeout_seconds,
            )

            parsed: dict[str, Any] | None = None
            for line in exec_proc.stdout.splitlines():
                if line.startswith("COLE_RESULT_JSON:"):
                    parsed = json.loads(line.split("COLE_RESULT_JSON:", 1)[1])
                    parsed.setdefault("ok", exec_proc.returncode == 0)
                    break

            if parsed is None:
                if exec_proc.returncode != 0:
                    return {
                        "ok": False,
                        "code": "COLAB_RUN_FAILED",
                        "error": exec_proc.stderr.strip() or exec_proc.stdout.strip() or f"Exit code {exec_proc.returncode}",
                        "hint": "Check `colectl auth status` and free-tier T4 availability.",
                        "outputs": [],
                    }
                return {"ok": True, "code": "OK", "outputs": [], "stdout": exec_proc.stdout.strip()}

            local_out_dir = Path(plan.output_dir)
            local_out_dir.mkdir(parents=True, exist_ok=True)
            local_outputs: list[str] = []
            for remote_file in parsed.get("outputs", []):
                local_target = local_out_dir / Path(remote_file).name
                dl_proc = subprocess.run(
                    [bin_path, "download", str(remote_file), str(local_target)],
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
                if dl_proc.returncode != 0:
                    return {
                        "ok": False,
                        "code": "COLAB_DOWNLOAD_FAILED",
                        "error": dl_proc.stderr.strip() or dl_proc.stdout.strip() or f"Failed to download {remote_file}.",
                        "outputs": local_outputs,
                    }
                local_outputs.append(str(local_target))

            parsed["outputs"] = local_outputs
            return parsed
        finally:
            subprocess.run(
                [bin_path, "stop"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )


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
