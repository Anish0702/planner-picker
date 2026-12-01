"""Compare timings of the same runs logged under two data roots (e.g. quiet vs contended machine).

Runs are paired on (problem_id, planner, repeat, stage). Because the seed depends only on
those keys, a paired run does the same work in both roots, except for PRM, which is not
reproducible from its seed. We only compare times on pairs with an identical validity-check count,
so any time difference comes from the machine and not the search. Solve-status flips and the
best-planner time bands are reported too, since a slower machine also turns near-timeout
solves into failures.

    python scripts/10_compare_timing.py --a data/pilot_v2_quiet --b data/pilot_v2
Writes results/<a name>/timing_vs_<b name>.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.data.run_log import read_runs  # noqa: E402

KEY = ["problem_id", "planner", "repeat", "stage"]
BAND_EDGES = [0, 0.01, 0.1, 1, 5.0001, np.inf]
BAND_LABELS = ["<10ms", "10-100ms", "0.1-1s", "1-5s", "unsolved"]
UNSOLVED_TIME = 1e9  # stands in for "never solved" so it lands in the last band


def load_runs(root: Path) -> pd.DataFrame:
    df = pd.DataFrame(read_runs(root))
    for col in ["time_s", "n_validity_checks"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["solved"] = df["solved_exact"].astype(str).isin(["1", "True", "true"])
    return df


def ratio_stats(b_time: pd.Series, a_time: pd.Series) -> dict:
    ratio = b_time / a_time
    return {"n": int(len(ratio)),
            "median_ratio_b_over_a": round(float(ratio.median()), 3),
            "p10": round(float(ratio.quantile(0.1)), 3),
            "p90": round(float(ratio.quantile(0.9)), 3),
            "median_ms_a": round(1000 * float(a_time.median()), 2),
            "median_ms_b": round(1000 * float(b_time.median()), 2)}


def best_time_bands(runs: pd.DataFrame) -> dict:
    """Problems per band of the best planner's median main-stage time."""
    main = runs[runs.stage == "main"]
    t = main.assign(t=np.where(main.solved, main.time_s, UNSOLVED_TIME))
    best = t.groupby(["problem_id", "planner"]).t.median().groupby("problem_id").min()
    bands = pd.cut(best, BAND_EDGES, labels=BAND_LABELS, right=False)
    return bands.value_counts().reindex(BAND_LABELS).fillna(0).astype(int).to_dict()


def compare(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    pairs = a.merge(b, on=KEY, suffixes=("_a", "_b"))
    both = pairs[pairs.solved_a & pairs.solved_b]
    same = both[both.n_validity_checks_a == both.n_validity_checks_b]
    flips = pairs[pairs.solved_a != pairs.solved_b]
    return {
        "paired_runs": int(len(pairs)),
        "both_solved": int(len(both)),
        "identical_work_runs": int(len(same)),
        "all_identical_work": {
            **ratio_stats(same.time_s_b, same.time_s_a),
            "checks_per_s_a": round(float(same.n_validity_checks_a.sum() / same.time_s_a.sum())),
            "checks_per_s_b": round(float(same.n_validity_checks_b.sum() / same.time_s_b.sum())),
        },
        "by_planner_identical_work": {p: ratio_stats(g.time_s_b, g.time_s_a)
                                      for p, g in same.groupby("planner")},
        "solve_flips": {
            "solved_in_a_only": int((flips.solved_a & ~flips.solved_b).sum()),
            "solved_in_b_only": int((~flips.solved_a & flips.solved_b).sum()),
            "problems_affected": int(flips.problem_id.nunique()),
        },
        "best_time_bands_a": best_time_bands(a),
        "best_time_bands_b_same_problems": best_time_bands(b[b.problem_id.isin(set(a.problem_id))]),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--a", type=Path, required=True, help="reference root, e.g. quiet")
    parser.add_argument("--b", type=Path, required=True, help="root to compare, e.g. contended")
    args = parser.parse_args()
    a_root, b_root = (REPO_ROOT / d if not d.is_absolute() else d for d in (args.a, args.b))
    result = {"a": str(args.a), "b": str(args.b), **compare(load_runs(a_root), load_runs(b_root))}
    out = REPO_ROOT / "results" / a_root.name / f"timing_vs_{b_root.name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
    print(f"wrote {out.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
