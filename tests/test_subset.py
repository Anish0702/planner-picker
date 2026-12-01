"""Tests for the stratified subset picker in scripts/09_subset_problems.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "subset", REPO_ROOT / "scripts" / "09_subset_problems.py")
subset = importlib.util.module_from_spec(spec)
spec.loader.exec_module(subset)


def test_pick_scenes_takes_first_n_per_family_and_level():
    levels = {f"{fam}-{i:05d}": {"level": ["v1", "hard"][i % 2]}
              for fam in ("table", "shelf") for i in range(6)}
    picked = subset.pick_scenes(levels, per_level=2)
    assert sorted(picked) == sorted([
        "table-00000", "table-00002", "table-00001", "table-00003",
        "shelf-00000", "shelf-00002", "shelf-00001", "shelf-00003"])
