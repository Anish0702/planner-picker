"""Tests for the frozen test split and distribution subset (scripts/12_freeze_split.py)."""

import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "freeze_split", Path(__file__).resolve().parent.parent / "scripts" / "12_freeze_split.py")
fs = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fs)


def fake_levels():
    levels = ["v1", "overhang", "overhang_b", "hard"]
    return {f"{fam}-{i:05d}": {"level": levels[i % 4]}
            for fam in ["table", "shelf", "bin", "fixture"] for i in range(40)}


def test_split_is_deterministic_stratified_and_dist_is_inside_test():
    first = fs.freeze(fake_levels(), 0.2, 16)
    assert first == fs.freeze(fake_levels(), 0.2, 16)
    # 16 strata of 10 scenes each -> 2 test scenes per stratum
    assert set(first["test_scenes_by_stratum"].values()) == {2}
    assert len(first["test_scenes"]) == 32
    assert set(first["dist_subset_scenes"]) <= set(first["test_scenes"])
    assert len(first["dist_subset_scenes"]) == 16
    assert all(p == 0.5 for p in first["dist_inclusion_prob_by_stratum"].values())
