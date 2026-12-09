from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class WorkflowKind(str, Enum):
    UPSCALE = "upscale"
    VOICE = "voice"
    SHORTS = "shorts"
    INVOICES = "invoices"
    VIDEO_EDIT = "video_edit"
    BLENDER3D = "blender3d"
    GPU_TEST = "gpu_test"


class JobStatus(str, Enum):
    STAGED = "staged"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class RuntimeSpec:
    gpu: str = "T4"
    ephemeral: bool = True
    high_mem: bool = False
    timeout_seconds: int = 1800


@dataclass
class JobPlan:
    job_id: str
    workflow: WorkflowKind
    input_paths: list[str]
    output_dir: str
    runtime_spec: RuntimeSpec = field(default_factory=RuntimeSpec)
    params: dict[str, Any] = field(default_factory=dict)
    status: JobStatus = JobStatus.STAGED


@dataclass(frozen=True)
class SlotLease:
    slot_id: int
    job_id: str
    pid: int
    acquired_at: float
    expires_at: float


@dataclass(frozen=True)
class CommandResult:
    ok: bool
    code: str = "OK"
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    hint: str | None = None


@dataclass(frozen=True)
class AuditEvent:
    job_id: str
    event_type: str
    payload: dict[str, Any]
    created_at: float
