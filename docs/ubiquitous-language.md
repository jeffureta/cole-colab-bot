# Ubiquitous Language — Cole (`cole-colab-bot`)

| Term | Meaning |
| :--- | :--- |
| **`WorkflowKind`** | One of the 6 supported media/document/3D workflows (`upscale`, `voice`, `shorts`, `invoices`, `video_edit`, `blender3d`) plus `gpu_test`. |
| **`RuntimeSpec`** | Target Colab execution environment: `gpu` (`T4` or `CPU` only), `ephemeral` (`True` by default, mandatory `True` for `invoices`), `high_mem` (`False` only), `timeout_seconds`. |
| **`ZeroCostPolicy`** | Hard `$0` guardrail: `allow_paid_tiers=False`, `allow_paid_apis=False`, `estimated_cost_usd=0.0`. Blocks `L4`/`A100`/`H100`, `--high-mem`, and paid external APIs with `COST_POLICY_BLOCKED`. |
| **`JobPlan`** | Staged preflight execution plan persisted to SQLite (`jobs` table) before any GPU run: `job_id`, `workflow`, `input_paths`, `output_dir`, `runtime_spec`, `params`, `status`. |
| **`SlotLease`** | Exclusive SQLite `BEGIN IMMEDIATE` concurrency lock (`slot_leases` table) preventing parallel free-tier Colab session collisions. |
| **`DropFolder`** | Standardized local directory under `data/inbox/<workflow>/` and `data/outbox/<job_id>/` (`0700` permissions, gitignored). |
| **`AuditEvent`** | Append-only structured event in `audit_log` (`job_staged`, `job_blocked_cost`, `slot_acquired`, `job_started`, `job_completed`, `job_failed`, `slot_released`, `staging_shredded`). |
| **`ColabTransport`** | Pluggable execution backend: `GoogleColabCliTransport` (live free Colab T4) or `MockColabTransport` (`--mock` offline simulator). |
