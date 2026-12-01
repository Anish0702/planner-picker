"""The frozen data-generation settings, read from configs/generation_v1.json.

Every run row records the values it was generated with, so a run can always be traced
back to its settings. Change them only by adding a new config file and bumping
schema_version, never by editing v1 in place.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = REPO_ROOT / "configs" / "generation_v1.json"


@dataclass(frozen=True)
class GenerationConfig:
    schema_version: int
    planners: tuple[str, ...]
    repeats: int
    timeout_s: float
    retry_timeout_s: float
    validity_resolution: float


def load_config(path: str | Path = DEFAULT_CONFIG) -> GenerationConfig:
    raw = json.loads(Path(path).read_text())
    return GenerationConfig(
        schema_version=int(raw["schema_version"]),
        planners=tuple(raw["planners"]),
        repeats=int(raw["repeats"]),
        timeout_s=float(raw["timeout_s"]),
        retry_timeout_s=float(raw["retry_timeout_s"]),
        validity_resolution=float(raw["validity_resolution"]),
    )
