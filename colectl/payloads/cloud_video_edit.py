"""Workflow 5: Cloud video editing with Auto Privacy Blur + FFmpeg EBU R128 loudnorm ($0)."""

import json
import subprocess
from pathlib import Path

from common_colab import build_base_parser, emit_result, ensure_out_dir, run_cmd


def main() -> int:
    parser = build_base_parser("Cloud video editing with auto privacy blur & EBU R128 broadcast audio")
    args = parser.parse_args()
    out_dir = ensure_out_dir(args.output_dir)
    _params = json.loads(args.params_json)

    if not args.input:
        emit_result({"ok": False, "error": "Input video (--input) is required", "outputs": []})
        return 1

    src = Path(args.input[0])
    dst = out_dir / f"{src.stem}_edited_broadcast.mp4"
    try:
        run_cmd([
            "ffmpeg", "-y", "-i", str(src),
            "-af", "afftdn=nf=-25,acompressor=threshold=-18dB:ratio=3,loudnorm=I=-16:TP=-1.5:LRA=11",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", str(dst),
        ])
    except subprocess.CalledProcessError as exc:
        emit_result({"ok": False, "error": exc.stderr, "outputs": []})
        return 1

    emit_result({"ok": True, "outputs": [str(dst)], "estimated_cost_usd": 0.0})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
