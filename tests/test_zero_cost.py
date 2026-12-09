import unittest

from colectl.models import JobPlan, RuntimeSpec, WorkflowKind
from colectl.zero_cost import ZeroCostError, ZeroCostGuard


class TestZeroCostGuard(unittest.TestCase):
    def test_allows_free_t4_and_cpu(self) -> None:
        for gpu in ("T4", "CPU"):
            plan = JobPlan(
                job_id="j1",
                workflow=WorkflowKind.UPSCALE,
                input_paths=["in.mp4"],
                output_dir="out",
                runtime_spec=RuntimeSpec(gpu=gpu, ephemeral=True, high_mem=False),
            )
            verdict = ZeroCostGuard.validate(plan)
            self.assertTrue(verdict.allowed)
            self.assertEqual(verdict.estimated_cost_usd, 0.0)

    def test_blocks_paid_gpus(self) -> None:
        for gpu in ("L4", "A100", "H100"):
            plan = JobPlan(
                job_id="j2",
                workflow=WorkflowKind.UPSCALE,
                input_paths=["in.mp4"],
                output_dir="out",
                runtime_spec=RuntimeSpec(gpu=gpu),
            )
            with self.assertRaises(ZeroCostError) as ctx:
                ZeroCostGuard.validate(plan)
            self.assertEqual(ctx.exception.code, "COST_POLICY_BLOCKED")

    def test_blocks_high_mem_and_paid_apis(self) -> None:
        plan_hm = JobPlan(
            job_id="j3",
            workflow=WorkflowKind.VOICE,
            input_paths=["in.wav"],
            output_dir="out",
            runtime_spec=RuntimeSpec(gpu="T4", high_mem=True),
        )
        with self.assertRaises(ZeroCostError) as ctx:
            ZeroCostGuard.validate(plan_hm)
        self.assertEqual(ctx.exception.code, "COST_POLICY_BLOCKED")

        for key in ("higgsfield", "openai", "auphonic", "paid_api", "compute_units"):
            plan_api = JobPlan(
                job_id="j4",
                workflow=WorkflowKind.BLENDER3D,
                input_paths=["scene.blend"],
                output_dir="out",
                params={key: True},
            )
            with self.assertRaises(ZeroCostError) as ctx2:
                ZeroCostGuard.validate(plan_api)
            self.assertEqual(ctx2.exception.code, "COST_POLICY_BLOCKED")

    def test_invoices_must_be_ephemeral(self) -> None:
        plan = JobPlan(
            job_id="j5",
            workflow=WorkflowKind.INVOICES,
            input_paths=["inv.pdf"],
            output_dir="out",
            runtime_spec=RuntimeSpec(gpu="T4", ephemeral=False),
        )
        with self.assertRaises(ZeroCostError) as ctx:
            ZeroCostGuard.validate(plan)
        self.assertEqual(ctx.exception.code, "COST_POLICY_BLOCKED")


if __name__ == "__main__":
    unittest.main()
