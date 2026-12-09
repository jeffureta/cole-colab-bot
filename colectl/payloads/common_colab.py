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
