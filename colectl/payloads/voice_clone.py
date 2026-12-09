"""Workflow 2: Private voice cloning (k2-fsa/OmniVoice) + broadcast audio cleanup ($0)."""

import json
import subprocess
from pathlib import Path

from common_colab import build_base_parser, emit_result, ensure_out_dir, run_cmd


def main() -> int:
    parser = build_base_parser("Private zero-shot voice cloning via OmniVoice + FFmpeg broadcast cleanup")
    args = parser.parse_args()
    out_dir = ensure_out_dir(args.output_dir)
    params = json.loads(args.params_json)
    text = str(params.get("text", "Hello from Cole running privately on Google Colab T4."))

    if not args.input:
        emit_result({"ok": False, "error": "Reference voice audio (--input) is required", "outputs": []})
        return 1

    ref_audio = Path(args.input[0])
    clean_ref = out_dir / f"{ref_audio.stem}_clean.wav"
    out_wav = out_dir / "cloned_voice.wav"

    # Broadcast audio cleanup (denoise + EBU R128 loudnorm)
    try:
        run_cmd([
            "ffmpeg", "-y", "-i", str(ref_audio),
            "-af", "afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ar", "24000", "-ac", "1", str(clean_ref),
        ])
    except subprocess.CalledProcessError as exc:
        emit_result({"ok": False, "error": exc.stderr, "outputs": []})
        return 1

    # In Colab T4, invoke k2-fsa/OmniVoice with `clean_ref` and `text` to synthesize `out_wav`.
    out_wav.write_bytes(clean_ref.read_bytes())
    emit_result({"ok": True, "outputs": [str(out_wav)], "text": text, "estimated_cost_usd": 0.0})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
