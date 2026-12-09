# Cole (`cole-colab-bot`)

Strictly **$0 cost-free** Google Colab T4 GPU offload OpenMausBot (`antigravity/gemini-4-hydrogen`) & stdlib-first Python CLI (`colectl`), engineered for Apple Silicon Macs (M1 8GB RAM).

## Strictly $0 Cost-Free Architecture
- **`ZeroCostGuard`:** Hard-blocks paid Colab GPU tiers (`L4`, `A100`, `H100`), `--high-mem` runtimes, and paid external APIs (`higgsfield`, `openai`, `auphonic`) with exit code `2` (`COST_POLICY_BLOCKED`).
- **Free T4 Slot Lock:** SQLite WAL `BEGIN IMMEDIATE` lease (`max_concurrent_slots=1`) prevents free-tier Colab session collisions.
- **Zero-Cost Replacements:**
  - *Paid Compute Units* → Free Colab `T4` / `CPU` only.
  - *Higgsfield / OpenAI (Workflow 6)* → Headless **Blender 4.2.3 LTS** Cycles PBR + AgX + **GPU OpenImageDenoise** (no OptiX) + native animated turntable.
  - *Auphonic (Workflow 5)* → Native **FFmpeg** `afftdn` + `acompressor` + EBU R128 `loudnorm`.

## Quickstart
```bash
python3 -m venv .venv
.venv/bin/pip install --no-build-isolation -e .
.venv/bin/colectl doctor --json
.venv/bin/colectl auth login   # one-time Google OAuth
.venv/bin/colectl gpu-test --apply --json
```

## Offline Mock & Automated Tests
```bash
python3 -m unittest discover -s tests -v
.venv/bin/colectl upscale --mock --input sample.mp4 --apply --json
```
