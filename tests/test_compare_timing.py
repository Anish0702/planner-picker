"""Tests for the quiet-vs-contended timing comparison (scripts/10_compare_timing.py)."""

import importlib.util
from pathlib import Path

import pandas as pd

SPEC = importlib.util.spec_from_file_location(
    "compare_timing", Path(__file__).resolve().parent.parent / "scripts" / "10_compare_timing.py")
ct = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ct)


def runs(rows):
    cols = ["problem_id", "planner", "repeat", "stage", "solved", "time_s", "n_validity_checks"]
    return pd.DataFrame(rows, columns=cols)


def test_ratio_only_on_identical_work_and_flips_counted():
    a = runs([("p0", "RRTConnect", 0, "main", True, 0.010, 100),
              ("p0", "BITstar", 0, "main", True, 0.020, 200),   # different work in b -> excluded
              ("p1", "RRTConnect", 0, "main", True, 4.0, 900)])
    b = runs([("p0", "RRTConnect", 0, "main", True, 0.050, 100),
              ("p0", "BITstar", 0, "main", True, 0.900, 999),
              ("p1", "RRTConnect", 0, "main", False, 5.0, 1200)])  # timed out in b only
    out = ct.compare(a, b)
    assert out["identical_work_runs"] == 1
    assert out["all_identical_work"]["median_ratio_b_over_a"] == 5.0
    assert out["solve_flips"] == {"solved_in_a_only": 1, "solved_in_b_only": 0,
                                  "problems_affected": 1}


def test_unsolved_problem_lands_in_unsolved_band():
    r = runs([("p0", "RRTConnect", 0, "main", False, 5.0, 10),
              ("p1", "RRTConnect", 0, "main", True, 0.005, 10)])
    bands = ct.best_time_bands(r)
    assert bands["unsolved"] == 1 and bands["<10ms"] == 1
