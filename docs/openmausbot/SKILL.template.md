# Cole Skill (`colectl`)

Run from `/Users/jeffureta/Documents/open-maus-bot/Cole`:

- Health: `.venv/bin/colectl doctor --json`
- Auth status: `.venv/bin/colectl auth status --json`
- GPU benchmark: `.venv/bin/colectl gpu-test --apply --json`
- Inbox: `.venv/bin/colectl inbox list --json`
- Slots: `.venv/bin/colectl slots status --json` / `.venv/bin/colectl slots reap --json`
- Workflows (stage): `.venv/bin/colectl <upscale|voice|shorts|invoices|video_edit|blender3d> --input <path> --json`
- Workflows (execute): add `--apply`
- Jobs: `.venv/bin/colectl jobs list --json` / `.venv/bin/colectl jobs show <job_id> --json`
