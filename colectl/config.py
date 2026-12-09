import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class ColeConfig:
    gpu_tier: str = "T4"
    allow_paid_tiers: bool = False
    allow_paid_apis: bool = False
    max_concurrent_slots: int = 1
    slot_ttl_seconds: int = 3600
    auto_shred_invoice_staging: bool = True


def save_config(path: Path, config: ColeConfig) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(config), indent=2) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def load_config(path: Path) -> ColeConfig:
    if not path.exists():
        cfg = ColeConfig()
        save_config(path, cfg)
        return cfg
    raw = json.loads(path.read_text(encoding="utf-8"))
    return ColeConfig(
        gpu_tier=str(raw.get("gpu_tier", "T4")),
        allow_paid_tiers=bool(raw.get("allow_paid_tiers", False)),
        allow_paid_apis=bool(raw.get("allow_paid_apis", False)),
        max_concurrent_slots=int(raw.get("max_concurrent_slots", 1)),
        slot_ttl_seconds=int(raw.get("slot_ttl_seconds", 3600)),
        auto_shred_invoice_staging=bool(raw.get("auto_shred_invoice_staging", True)),
    )
