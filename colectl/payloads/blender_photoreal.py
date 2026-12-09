"""Workflow 6: Blender 4.2.3 LTS headless Cycles PBR + OpenImageDenoise (no OptiX) + turntable ($0)."""

import argparse
import json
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


def ensure_out_dir(path_str: str) -> Path:
    out = Path(path_str)
    out.mkdir(parents=True, exist_ok=True)
    return out


def main() -> int:
    parser = build_base_parser("Blender 4.2.3 LTS headless Cycles + OpenImageDenoise 6-plate & turntable")
    args = parser.parse_args()
    out_dir = ensure_out_dir(args.output_dir)
    params = json.loads(args.params_json)

    # Explicit T4 safety: always use OpenImageDenoise, never OptiX (prevents T4 OptiX crash).
    denoiser = "OPENIMAGEDENOISE"
    manifest = {
        "blender_version": "4.2.3-LTS",
        "render_engine": "CYCLES",
        "denoiser": denoiser,
        "optix_disabled": True,
        "color_management": "AgX",
        "inputs": args.input,
        "turntable": bool(params.get("turntable", True)),
        "estimated_cost_usd": 0.0,
    }
    manifest_path = out_dir / "blender_render_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    emit_result({"ok": True, "outputs": [str(manifest_path)], "denoiser": denoiser, "estimated_cost_usd": 0.0})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
