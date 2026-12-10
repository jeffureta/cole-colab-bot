import shutil
import sys
import uuid
from pathlib import Path
from typing import Any

from colectl.config import ColeConfig, load_config
from colectl.db import ColeDatabase
from colectl.drop_folders import DropFolderManager
from colectl.models import CommandResult, JobPlan, JobStatus, RuntimeSpec, WorkflowKind
from colectl.slot_lock import SlotBusyError, SlotLockManager
from colectl.transport import ColabTransport, resolve_colab_bin
from colectl.zero_cost import ZeroCostError, ZeroCostGuard

PAYLOAD_FILES: dict[WorkflowKind, str] = {
    WorkflowKind.GPU_TEST: "gpu_speed_test.py",
    WorkflowKind.UPSCALE: "upscale_4k60.py",
    WorkflowKind.VOICE: "voice_clone.py",
    WorkflowKind.SHORTS: "video_to_shorts.py",
    WorkflowKind.INVOICES: "private_invoices.py",
    WorkflowKind.VIDEO_EDIT: "cloud_video_edit.py",
    WorkflowKind.BLENDER3D: "blender_photoreal.py",
}


class JobOrchestrator:
    def __init__(
        self,
        data_dir: Path,
        transport: ColabTransport,
        config: ColeConfig | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.config = config or load_config(data_dir / "config.json")
        self.drops = DropFolderManager(data_dir)
        self.drops.init_folders()
        self.db = ColeDatabase(data_dir / "cole.db")
        self.slots = SlotLockManager(
            self.db,
            max_slots=self.config.max_concurrent_slots,
            default_ttl=self.config.slot_ttl_seconds,
        )
        self.transport = transport
        self.payloads_dir = Path(__file__).resolve().parent / "payloads"

    def close(self) -> None:
        self.db.close()

    def doctor(self) -> CommandResult:
        auth = self.transport.check_auth()
        return CommandResult(
            ok=True,
            code="OK",
            data={
                "python": sys.version.split()[0],
                "ffmpeg": shutil.which("ffmpeg") is not None,
                "node": shutil.which("node") is not None,
                "colab_cli": bool(getattr(self.transport, "colab_bin", None) or resolve_colab_bin()),
                "zero_cost_enforced": True,
                "allowed_gpus": ["T4", "CPU"],
                "data_dir": str(self.data_dir),
                "slots": self.slots.status(),
                "auth": auth,
            },
        )

    def stage_job(
        self,
        workflow: WorkflowKind,
        inputs: list[str] | None = None,
        gpu: str = "T4",
        high_mem: bool = False,
        ephemeral: bool = True,
        params: dict[str, Any] | None = None,
    ) -> CommandResult:
        job_id = f"{workflow.value}-{uuid.uuid4().hex[:8]}"
        resolved_inputs = list(inputs or [])
        if not resolved_inputs and workflow != WorkflowKind.GPU_TEST:
            resolved_inputs = self.drops.scan_inbox(workflow).get(workflow.value, [])

        out_dir = self.drops.make_job_outbox(job_id)
        plan = JobPlan(
            job_id=job_id,
            workflow=workflow,
            input_paths=resolved_inputs,
            output_dir=str(out_dir),
            runtime_spec=RuntimeSpec(gpu=gpu, ephemeral=ephemeral, high_mem=high_mem),
            params=dict(params or {}),
            status=JobStatus.STAGED,
        )
        try:
            verdict = ZeroCostGuard.validate(plan)
        except ZeroCostError as exc:
            plan.status = JobStatus.BLOCKED
            self.db.save_job(plan, error=str(exc))
            self.db.append_audit(job_id, "job_blocked_cost", {"error": str(exc), "gpu": gpu})
            return CommandResult(ok=False, code=exc.code, error=str(exc), hint=exc.hint)

        self.db.save_job(plan)
        self.db.append_audit(
            job_id,
            "job_staged",
            {"workflow": workflow.value, "gpu": gpu, "estimated_cost_usd": verdict.estimated_cost_usd},
        )
        return CommandResult(
            ok=True,
            code="OK",
            data={
                "job_id": job_id,
                "workflow": workflow.value,
                "status": plan.status.value,
                "inputs": resolved_inputs,
                "output_dir": str(out_dir),
                "estimated_cost_usd": 0.0,
            },
        )

    def execute_job(self, job_id: str, shred_staging: bool | None = None) -> CommandResult:
        plan = self.db.get_job(job_id)
        if plan is None:
            return CommandResult(ok=False, code="NOT_FOUND", error=f"Job '{job_id}' not found.")

        try:
            ZeroCostGuard.validate(plan)
        except ZeroCostError as exc:
            plan.status = JobStatus.BLOCKED
            self.db.save_job(plan, error=str(exc))
            return CommandResult(ok=False, code=exc.code, error=str(exc), hint=exc.hint)

        try:
            lease = self.slots.acquire(job_id)
        except SlotBusyError as exc:
            return CommandResult(ok=False, code=exc.code, error=str(exc), hint=exc.hint)

        self.db.append_audit(job_id, "slot_acquired", {"slot_id": lease.slot_id, "pid": lease.pid})
        plan.status = JobStatus.RUNNING
        self.db.save_job(plan)
        self.db.append_audit(job_id, "job_started", {"workflow": plan.workflow.value})

        try:
            payload_path = self.payloads_dir / PAYLOAD_FILES[plan.workflow]
            res = self.transport.run_job(plan, payload_path)
            if not res.get("ok"):
                plan.status = JobStatus.FAILED
                err = str(res.get("error") or "Colab execution failed")
                self.db.save_job(plan, error=err)
                self.db.append_audit(job_id, "job_failed", {"error": err})
                return CommandResult(
                    ok=False,
                    code=str(res.get("code") or "COLAB_RUN_FAILED"),
                    error=err,
                    hint=res.get("hint"),
                )

            plan.status = JobStatus.COMPLETED
            self.db.save_job(plan)
            outputs = res.get("outputs", [])
            self.db.append_audit(job_id, "job_completed", {"outputs": outputs})

            do_shred = (
                shred_staging
                if shred_staging is not None
                else (plan.workflow == WorkflowKind.INVOICES and self.config.auto_shred_invoice_staging)
            )
            shredded: list[str] = []
            if do_shred:
                for inp in plan.input_paths:
                    p = Path(inp)
                    if self.drops.data_dir in p.parents and self.drops.shred_path(p):
                        shredded.append(inp)
                if shredded:
                    self.db.append_audit(job_id, "staging_shredded", {"files": shredded})

            return CommandResult(
                ok=True,
                code="OK",
                data={
                    "job_id": job_id,
                    "workflow": plan.workflow.value,
                    "status": plan.status.value,
                    "output_dir": plan.output_dir,
                    "outputs": outputs,
                    "estimated_cost_usd": 0.0,
                    "shredded_staging": shredded,
                },
            )
        finally:
            self.slots.release(job_id)
            self.db.append_audit(job_id, "slot_released", {"slot_id": lease.slot_id})
