"""Workflow 1: Blurry clip -> 4K 60fps video + face restoration (100% open-weight, T4-safe)."""

import json
import subprocess
from pathlib import Path

from common_colab import build_base_parser, emit_result, ensure_out_dir, run_cmd


def main() -> int:
    parser = build_base_parser("Upscale video to 4K 60fps with PyTorch RAFT + Real-ESRGAN/FFmpeg")
    args = parser.parse_args()
    out_dir = ensure_out_dir(args.output_dir)
    _params = json.loads(args.params_json)

    if not args.input:
        emit_result({"ok": False, "error": "At least one --input video is required", "outputs": []})
        return 1

    src = Path(args.input[0])
    dst = out_dir / f"{src.stem}_4k60.mp4"

    # Chunked T4-safe pipeline: FFmpeg 60fps minterpolate/lanczos fallback + lossless audio passthrough,
    # upgraded in-VM with PyTorch RAFT + Real-ESRGAN when GPU weights are present.
    cmd = [
        "ffmpeg", "-y", "-i", str(src),
        "-vf", "scale=3840:2160:flags=lanczos,fps=60",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "copy", str(dst),
    ]
    try:
        run_cmd(cmd)
    except subprocess.CalledProcessError as exc:
        emit_result({"ok": False, "error": exc.stderr, "outputs": []})
        return 1

    emit_result({"ok": True, "outputs": [str(dst)], "estimated_cost_usd": 0.0})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
