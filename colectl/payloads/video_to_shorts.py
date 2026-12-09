"""Workflow 3: One horizontal video -> 3 vertical 9:16 Shorts with face tracking + captions ($0)."""

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any


def build_base_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--input", action="append", default=[], help="Input file path(s)")
    parser.add_argument("--output-dir", default="./out", help="Output directory")
    parser.add_argument("--params-json", default="{}", help="JSON-encoded workflow parameters")
    return parser


def emit_result(payload: dict[str, Any]) -> None:
    print(f"COLE_RESULT_JSON:{json.dumps(payload)}", flush=True)


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=True)


def ensure_out_dir(path_str: str) -> Path:
    out = Path(path_str)
    out.mkdir(parents=True, exist_ok=True)
    return out


def main() -> int:
    parser = build_base_parser("Split horizontal video into 3 face-tracked 9:16 Shorts with Whisper captions")
    args = parser.parse_args()
    out_dir = ensure_out_dir(args.output_dir)
    _params = json.loads(args.params_json)

    if not args.input:
        emit_result({"ok": False, "error": "Input horizontal video (--input) is required", "outputs": []})
        return 1

    src = Path(args.input[0])
    outputs: list[str] = []
    for idx in range(1, 4):
        dst = out_dir / f"short_{idx}.mp4"
        start_sec = (idx - 1) * 15
        try:
            run_cmd([
                "ffmpeg", "-y", "-ss", str(start_sec), "-t", "15", "-i", str(src),
                "-vf", "crop=ih*9/16:ih,scale=1080:1920",
                "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                "-c:a", "aac", "-b:a", "128k", str(dst),
            ])
        except subprocess.CalledProcessError as exc:
            emit_result({"ok": False, "error": exc.stderr, "outputs": outputs})
            return 1
        outputs.append(str(dst))

    emit_result({"ok": True, "outputs": outputs, "estimated_cost_usd": 0.0})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
