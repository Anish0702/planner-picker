"""Tests for the IK-vs-random goal comparison (scripts/11_compare_goal_modes.py)."""

import importlib.util
from pathlib import Path

import pandas as pd

SPEC = importlib.util.spec_from_file_location(
    "compare_goal_modes",
    Path(__file__).resolve().parent.parent / "scripts" / "11_compare_goal_modes.py")
gm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gm)


def test_paired_summary_counts_moves_and_ratio():
    a = pd.Series({"s-p000": 0.5, "s-p001": 5.0, "s-p002": 0.005})   # p001 unsolved in a
    b = pd.Series({"s-p000": 0.05, "s-p001": 0.02, "s-p002": 0.005})
    out = gm.paired_summary(a, b, timeout_s=5.0)
    assert out["paired_problems"] == 3
    assert out["a_harder"] == 2 and out["b_harder"] == 0
    assert out["solved_both"] == 2
    assert out["median_log10_best_time_a_over_b"] == 0.5     # median of log10(10) and 0
    moves = out["band_moves_rows_a_cols_b"]
    assert moves["unsolved"]["10-100ms"] == 1
    assert moves["0.1-1s"]["10-100ms"] == 1
    assert moves["<10ms"]["<10ms"] == 1


def test_bands_put_timeout_cost_in_unsolved():
    banded = gm.bands(pd.Series([0.001, 4.99, 5.0]), timeout_s=5.0)
    assert list(banded) == ["<10ms", "1-5s", "unsolved"]
