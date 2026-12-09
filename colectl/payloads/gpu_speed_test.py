"""Free Colab T4 GPU verification & FP16 throughput benchmark."""

import argparse
import json
import time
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
    parser = build_base_parser("Verify free Colab T4 GPU and run FP16 matmul benchmark")
    args = parser.parse_args()
    out_dir = ensure_out_dir(args.output_dir)

    import torch  # type: ignore

    cuda_ok = torch.cuda.is_available()
    device_name = torch.cuda.get_device_name(0) if cuda_ok else "CPU"
    vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2) if cuda_ok else 0.0

    tflops = 0.0
    if cuda_ok:
        a = torch.randn((4096, 4096), device="cuda", dtype=torch.float16)
        b = torch.randn((4096, 4096), device="cuda", dtype=torch.float16)
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        for _ in range(10):
            _ = a @ b
        torch.cuda.synchronize()
        dt = (time.perf_counter() - t0) / 10.0
        tflops = round((2 * (4096**3)) / dt / 1e12, 2)

    report = {
        "cuda_available": cuda_ok,
        "device_name": device_name,
        "vram_gb": vram_gb,
        "fp16_tflops": tflops,
        "estimated_cost_usd": 0.0,
    }
    report_path = out_dir / "gpu_benchmark.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    emit_result({"ok": True, "outputs": [str(report_path)], "report": report})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
