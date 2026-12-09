import argparse
import json
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any

from colectl.models import CommandResult, WorkflowKind
from colectl.runner import JobOrchestrator
from colectl.transport import GoogleColabCliTransport, MockColabTransport

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
WORKFLOW_COMMANDS = ("upscale", "voice", "shorts", "invoices", "video_edit", "blender3d")


def _parse_params(items: list[str]) -> dict[str, Any]:
    parsed: dict[str, Any] = {}
    for item in items:
        if "=" not in item:
            parsed[item] = True
            continue
        k, v = item.split("=", 1)
        if v.lower() in ("true", "false"):
            parsed[k] = v.lower() == "true"
        else:
            parsed[k] = v
    return parsed


def _emit(result: CommandResult, as_json: bool, compact: bool) -> int:
    payload = asdict(result)
    if as_json:
        print(json.dumps(payload, indent=2))
    elif compact:
        print(json.dumps(payload, separators=(",", ":")))
    else:
        status = "OK" if result.ok else f"ERROR ({result.code})"
        print(f"[{status}] {result.error or json.dumps(result.data)}")
        if result.hint:
            print(f"Hint: {result.hint}")
    if result.ok:
        return 0
    return 2 if result.code == "COST_POLICY_BLOCKED" else 1


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Emit formatted JSON output")
    common.add_argument("--compact", action="store_true", default=argparse.SUPPRESS, help="Emit compact single-line JSON")
    common.add_argument("--mock", action="store_true", default=argparse.SUPPRESS, help="Use offline MockColabTransport")
    common.add_argument("--data-dir", type=Path, default=argparse.SUPPRESS, help="Data directory path")

    parser = argparse.ArgumentParser(prog="colectl", description="Strictly $0 Google Colab T4 offload CLI")
    parser.add_argument("--json", action="store_true", help="Emit formatted JSON output")
    parser.add_argument("--compact", action="store_true", help="Emit compact single-line JSON")
    parser.add_argument("--mock", action="store_true", help="Use offline MockColabTransport")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="Data directory path")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", parents=[common], help="Check local tooling, auth, drop folders, and $0 policy")

    auth_p = sub.add_parser("auth", parents=[common], help="Manage Google Colab OAuth")
    auth_p.add_argument("action", choices=("status", "login", "logout"))

    gpu_p = sub.add_parser("gpu-test", parents=[common], help="Run free Colab T4 GPU speed test")
    gpu_p.add_argument("--apply", action="store_true", help="Execute immediately")

    inbox_p = sub.add_parser("inbox", parents=[common], help="Manage local drop folders")
    inbox_p.add_argument("action", choices=("init", "list"))

    slots_p = sub.add_parser("slots", parents=[common], help="Inspect or reap Colab slot leases")
    slots_p.add_argument("action", choices=("status", "reap"))

    stage_p = sub.add_parser("stage", parents=[common], help="Stage a workflow JobPlan without running")
    stage_p.add_argument("workflow", choices=[w.value for w in WorkflowKind])
    stage_p.add_argument("--input", action="append", default=[], help="Input file path")
    stage_p.add_argument("--gpu", default="T4", help="Target GPU (T4 or CPU only)")
    stage_p.add_argument("--high-mem", action="store_true", help="Blocked by $0 policy")
    stage_p.add_argument("--param", action="append", default=[], help="Extra key=value param")

    run_p = sub.add_parser("run", parents=[common], help="Execute a staged JobPlan by ID")
    run_p.add_argument("job_id")

    jobs_p = sub.add_parser("jobs", parents=[common], help="Inspect job history and audit log")
    jobs_p.add_argument("action", choices=("list", "show", "audit"))
    jobs_p.add_argument("job_id", nargs="?")

    for wf in WORKFLOW_COMMANDS:
        wp = sub.add_parser(wf, parents=[common], help=f"Stage or run {wf} workflow on free Colab T4")
        wp.add_argument("--input", action="append", default=[], help="Input file path")
        wp.add_argument("--gpu", default="T4", help="Target GPU (T4 or CPU only)")
        wp.add_argument("--high-mem", action="store_true", help="Blocked by $0 policy")
        wp.add_argument("--param", action="append", default=[], help="Extra key=value param")
        wp.add_argument("--apply", action="store_true", help="Execute immediately after staging")
        wp.add_argument("--shred-staging", action="store_true", help="Shred input files inside data/inbox")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    transport = MockColabTransport() if args.mock else GoogleColabCliTransport()
    orch = JobOrchestrator(args.data_dir, transport)
    try:
        cmd = args.command
        if cmd == "doctor":
            return _emit(orch.doctor(), args.json, args.compact)
        if cmd == "auth":
            if args.action == "status":
                return _emit(CommandResult(ok=True, data=transport.check_auth()), args.json, args.compact)
            colab_bin = getattr(transport, "colab_bin", None)
            if not colab_bin:
                return _emit(
                    CommandResult(
                        ok=False,
                        code="COLAB_CLI_MISSING",
                        error="google-colab-cli (`colab`) not found.",
                        hint="Install google-colab-cli into .venv first.",
                    ),
                    args.json,
                    args.compact,
                )
            proc = subprocess.run([colab_bin, "auth", args.action])
            return _emit(CommandResult(ok=proc.returncode == 0, data={"action": args.action}), args.json, args.compact)
        if cmd == "inbox":
            if args.action == "init":
                orch.drops.init_folders()
            return _emit(CommandResult(ok=True, data={"inbox": orch.drops.scan_inbox()}), args.json, args.compact)
        if cmd == "slots":
            if args.action == "reap":
                reaped = orch.slots.reap_stale()
                return _emit(CommandResult(ok=True, data={"reaped": reaped, **orch.slots.status()}), args.json, args.compact)
            return _emit(CommandResult(ok=True, data=orch.slots.status()), args.json, args.compact)
        if cmd == "jobs":
            if args.action == "list":
                return _emit(CommandResult(ok=True, data={"jobs": orch.db.list_jobs()}), args.json, args.compact)
            if not args.job_id:
                return _emit(CommandResult(ok=False, code="USAGE_ERROR", error="job_id is required"), args.json, args.compact)
            if args.action == "show":
                job = orch.db.get_job(args.job_id)
                if job is None:
                    return _emit(CommandResult(ok=False, code="NOT_FOUND", error=f"Job '{args.job_id}' not found"), args.json, args.compact)
                return _emit(CommandResult(ok=True, data=asdict(job)), args.json, args.compact)
            return _emit(CommandResult(ok=True, data={"audit": orch.db.get_audit(args.job_id)}), args.json, args.compact)
        if cmd == "gpu-test":
            staged = orch.stage_job(WorkflowKind.GPU_TEST)
            if not staged.ok or not args.apply:
                return _emit(staged, args.json, args.compact)
            return _emit(orch.execute_job(staged.data["job_id"]), args.json, args.compact)
        if cmd == "stage":
            res = orch.stage_job(
                WorkflowKind(args.workflow),
                inputs=args.input,
                gpu=args.gpu,
                high_mem=args.high_mem,
                params=_parse_params(args.param),
            )
            return _emit(res, args.json, args.compact)
        if cmd == "run":
            return _emit(orch.execute_job(args.job_id), args.json, args.compact)
        if cmd in WORKFLOW_COMMANDS:
            staged = orch.stage_job(
                WorkflowKind(cmd),
                inputs=args.input,
                gpu=args.gpu,
                high_mem=args.high_mem,
                params=_parse_params(args.param),
            )
            if not staged.ok or not args.apply:
                return _emit(staged, args.json, args.compact)
            return _emit(
                orch.execute_job(staged.data["job_id"], shred_staging=args.shred_staging or None),
                args.json,
                args.compact,
            )
        return 2
    finally:
        orch.close()
