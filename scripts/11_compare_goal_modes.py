"""Compare two data roots with the same scenes and starts but different goals (IK vs random).

Pilot v3 generates ik_pose and random_joint problems from the same seeds, so problem
`<scene>-p003` has the same scene and the same start config in both roots; only the
goal differs. Pairing on problem_id therefore isolates what IK goals do to difficulty.

Difficulty per problem = the best planner's mean main-stage cost (a failure costs the
timeout), exactly as in 07_pilot_report.py. If root A has ik_targets.json, A's bands
are also split by goal face (top vs side) and family, to check sampling bias.

    python scripts/11_compare_goal_modes.py --a data/pilot_v3_ik --b data/pilot_v3_rj
Writes results/<a name>/goal_modes_vs_<b name>.json.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import load_config  # noqa: E402

_spec = importlib.util.spec_from_file_location("pilot_report",
                                               REPO_ROOT / "scripts" / "07_pilot_report.py")
report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(report)


def band_labels(timeout_s: float) -> list[str]:
    return ["<10ms", "10-100ms", "0.1-1s", f"1-{timeout_s:g}s", "unsolved"]


def bands(best: pd.Series, timeout_s: float) -> pd.Series:
    edges = [0.0] + report.DIFFICULTY_BANDS_S + [timeout_s - 1e-9, np.inf]
    return pd.cut(best, edges, labels=band_labels(timeout_s), right=False)


def best_cost(data_root: Path, timeout_s: float) -> tuple[pd.Series, int]:
    """Best planner's mean cost per problem, and how many stay unsolved after the retry."""
    runs = report.load_runs(data_root)
    best = report.cost_table(runs[runs["stage"] == "main"], timeout_s).min(axis=1)
    retry = runs[runs["stage"] == "retry"]
    still_unsolved = int((retry.groupby("problem_id")["solved_exact"].max() == 0).sum())
    return best, still_unsolved


def paired_summary(best_a: pd.Series, best_b: pd.Series, timeout_s: float) -> dict:
    """How the same problems move between bands when only the goal changes."""
    common = best_a.index.intersection(best_b.index)
    a, b = best_a[common], best_b[common]
    solved_both = (a < timeout_s) & (b < timeout_s)
    log_ratio = np.log10(a[solved_both] / b[solved_both])
    labels = band_labels(timeout_s)
    moves = pd.crosstab(bands(a, timeout_s), bands(b, timeout_s), dropna=False)
    moves = moves.reindex(index=labels, columns=labels, fill_value=0)
    return {
        "paired_problems": int(len(common)),
        "a_harder": int((a > b).sum()),
        "b_harder": int((b > a).sum()),
        "solved_both": int(solved_both.sum()),
        "median_log10_best_time_a_over_b": round(float(log_ratio.median()), 3),
        "band_moves_rows_a_cols_b": {r: {c: int(moves.loc[r, c]) for c in labels} for r in labels},
    }


def bands_by_goal_face(data_root: Path, best: pd.Series, timeout_s: float) -> dict | None:
    path = data_root / "ik_targets.json"
    if not path.exists():
        return None
    targets = json.loads(path.read_text())
    family = best.index.str.split("-").str[0]
    face = best.index.map(lambda pid: "top" if targets[pid]["axis"] == 2 else "side")
    out = {}
    for (fam, fc), grp in best.groupby([family, face]):
        counts = bands(grp, timeout_s).value_counts().reindex(band_labels(timeout_s))
        out[f"{fam}/{fc}"] = {"problems": int(len(grp)), **{k: int(v) for k, v in counts.items()}}
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--a", type=Path, required=True, help="e.g. data/pilot_v3_ik")
    parser.add_argument("--b", type=Path, required=True, help="e.g. data/pilot_v3_rj")
    args = parser.parse_args()
    a_root, b_root = (REPO_ROOT / d if not d.is_absolute() else d for d in (args.a, args.b))
    timeout_s = load_config().timeout_s

    best_a, unsolved_a = best_cost(a_root, timeout_s)
    best_b, unsolved_b = best_cost(b_root, timeout_s)
    labels = band_labels(timeout_s)
    result = {
        "a": str(args.a), "b": str(args.b),
        "bands_a": bands(best_a, timeout_s).value_counts().reindex(labels).astype(int).to_dict(),
        "bands_b": bands(best_b, timeout_s).value_counts().reindex(labels).astype(int).to_dict(),
        "still_unsolved_after_retry": {"a": unsolved_a, "b": unsolved_b},
        **paired_summary(best_a, best_b, timeout_s),
        "bands_a_by_family_and_goal_face": bands_by_goal_face(a_root, best_a, timeout_s),
    }
    out = REPO_ROOT / "results" / a_root.name / f"goal_modes_vs_{b_root.name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
    print(f"wrote {out.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
