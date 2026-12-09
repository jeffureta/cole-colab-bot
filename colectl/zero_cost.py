from dataclasses import dataclass

from colectl.models import JobPlan, WorkflowKind

ALLOWED_FREE_GPUS = frozenset({"T4", "CPU"})
FORBIDDEN_PAID_PARAMS = frozenset(
    {"higgsfield", "openai", "auphonic", "paid_api", "compute_units"}
)


class ZeroCostError(Exception):
    def __init__(self, message: str, hint: str = "Use free --gpu T4 or CPU with $0 open-weight defaults.") -> None:
        super().__init__(message)
        self.code = "COST_POLICY_BLOCKED"
        self.hint = hint


@dataclass(frozen=True)
class ZeroCostVerdict:
    allowed: bool
    estimated_cost_usd: float = 0.0
    reason: str = "Verified $0 free-tier T4/CPU open-weight execution."


class ZeroCostGuard:
    @staticmethod
    def validate(plan: JobPlan) -> ZeroCostVerdict:
        gpu = plan.runtime_spec.gpu.upper()
        if gpu not in ALLOWED_FREE_GPUS:
            raise ZeroCostError(
                f"GPU tier '{plan.runtime_spec.gpu}' is blocked by strict $0 policy.",
                hint="Switch to free --gpu T4 or --gpu CPU.",
            )
        if plan.runtime_spec.high_mem:
            raise ZeroCostError(
                "High-memory Colab runtime is blocked by strict $0 policy.",
                hint="Remove --high-mem to stay on free-tier Colab.",
            )
        for key, value in plan.params.items():
            if key.lower() in FORBIDDEN_PAID_PARAMS and value not in (None, False, "", 0):
                raise ZeroCostError(
                    f"Paid API/feature '{key}' is blocked by strict $0 policy.",
                    hint="Cole uses 100% free open-weight models and FFmpeg/Blender.",
                )
        if plan.workflow == WorkflowKind.INVOICES and not plan.runtime_spec.ephemeral:
            raise ZeroCostError(
                "Private invoices workflow requires ephemeral=True (no --keep).",
                hint="Remove --keep so the Colab runtime tears down immediately.",
            )
        return ZeroCostVerdict(allowed=True, estimated_cost_usd=0.0)
