"""Restart baselines vs learned give-up, on the 12-repeat distribution subset.

Sampling-based planners have heavy-tailed solve times, and restarting a run that is taking
long can beat waiting (Wedge & Branicky, AAAI 2008; Amato, Ashur & Har-Peled, 2025). That
is the strongest non-learned rival to learned compute budgeting, so it is simulated here
from the empirical solve-time distribution of each problem (12 independent seeded runs per
planner, configs/generation_v1_dist.json):

  single     one 5 s run of the SBS
  fixed-c    restart the SBS every c seconds, within the same 5 s total budget
  luby-u     restart lengths u * (1,1,2,1,1,2,4,...) (Luby, Sinclair & Zuckerman 1993), 5 s total
  learned    give-up model (+ optionally the best restart scheme when not giving up)

Same cost model as scripts/19_budget_eval.py: time spent; +20 s retry if the attempt fails;
giving up costs 20 s if the problem is solvable, 0 if not; learned policies pay features +
inference. A problem is solvable if any of its 60 runs (5 planners x 12) solved it.
Cutoffs c and units u are tuned on TRAIN scenes of the main root (2 repeats, resampled);
the subset itself is test scenes only and is scored once.

Run (after scripts/17_build_dataset.py on both roots):
    OMP_NUM_THREADS=1 python scripts/22_restart_baselines.py --main-root data/ml6b --dist-root data/ml6b_dist
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.features.cheap import FEATURE_COLUMNS  # noqa: E402

TIMEOUT, PENALTY = 5.0, 20.0
CUTOFFS = [0.05, 0.1, 0.2, 0.5, 1.0, 2.0]
UNITS = [0.01, 0.02, 0.05, 0.1, 0.2]
HGB = dict(max_iter=150, learning_rate=0.06, max_leaf_nodes=15, l2_regularization=1.0, random_state=0)


def luby(i: int) -> int:
    """i-th term (1-based) of the Luby sequence 1,1,2,1,1,2,4,1,1,2,1,1,2,4,8,..."""
    k = 1
    while (1 << k) - 1 < i:
        k += 1
    return 1 << (k - 1) if i == (1 << k) - 1 else luby(i - (1 << (k - 1)) + 1)


def schedule(kind: str, param: float) -> list[float]:
    """Restart lengths filling the 5 s budget."""
    lengths, total, i = [], 0.0, 1
    while total < TIMEOUT - 1e-9:
        step = param if kind == "fixed" else param * luby(i)
        step = min(step, TIMEOUT - total)
        lengths.append(step)
        total += step
        i += 1
    return lengths


def attempt_cost(solved: np.ndarray, times: np.ndarray, lengths: list[float], rng=None) -> tuple[float, float]:
    """Exact expected (cost, P(solved)) of one budgeted attempt with the given restart
    lengths, each restart an independent draw from the problem's empirical runs.

    Restart j succeeds with q_j = P(solved and t <= L_j); reaching it has probability
    prod_{k<j}(1 - q_k). A success in restart j costs the earlier lengths plus
    E[t | t <= L_j]; failing every restart costs the whole budget plus the 20 s retry.
    (Replaced a Monte Carlo version that was too slow in pure Python, 18 Nov.)
    """
    ok_times = times[solved]
    n = len(times)
    expected, reach, spent_before = 0.0, 1.0, 0.0
    for length in lengths:
        hit = ok_times[ok_times <= length + 1e-12]
        q = len(hit) / n
        if q > 0:
            expected += reach * q * (spent_before + hit.mean())
        reach *= 1.0 - q
        spent_before += length
    expected += reach * (spent_before + PENALTY)
    return expected, 1.0 - reach


def runs_by_problem(root: Path, planner: str):
    runs = pd.read_parquet(root / "processed" / "main_runs.parquet")
    runs = runs[runs["planner"] == planner]
    return {pid: (g["solved"].to_numpy().astype(bool), g["time_s"].to_numpy(float))
            for pid, g in runs.groupby("problem_id")}


def solvable_set(root: Path) -> set[str]:
    runs = pd.read_parquet(root / "processed" / "main_runs.parquet")
    return set(runs.loc[runs["solved"] == 1, "problem_id"])


def policy_cost(pids, runs, solvable, lengths, rng, give_up=None, overhead=None):
    costs = []
    for j, pid in enumerate(pids):
        over = 0.0 if overhead is None else overhead[j]
        if give_up is not None and give_up[j]:
            costs.append(over + (PENALTY if pid in solvable else 0.0))
            continue
        s, t = runs[pid]
        costs.append(over + attempt_cost(s, t, lengths, rng)[0])
    return np.array(costs)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--main-root", type=Path, required=True)
    parser.add_argument("--dist-root", type=Path, required=True)
    parser.add_argument("--planner", default="RRTConnect", help="the SBS of the main analysis")
    args = parser.parse_args()
    main_root = args.main_root if args.main_root.is_absolute() else REPO_ROOT / args.main_root
    dist_root = args.dist_root if args.dist_root.is_absolute() else REPO_ROOT / args.dist_root
    rng = np.random.default_rng(0)

    prob = pd.read_parquet(main_root / "processed" / "per_problem.parquet").set_index("problem_id")
    train = prob[prob["split"] == "train"]
    tr_runs, tr_solv = runs_by_problem(main_root, args.planner), solvable_set(main_root)
    dist_runs, dist_solv = runs_by_problem(dist_root, args.planner), solvable_set(dist_root)
    pids = sorted(set(dist_runs) & set(prob.index))
    n_reps = int(np.median([len(v[1]) for v in dist_runs.values()]))
    print(f"{len(pids)} subset problems, {n_reps} runs each of {args.planner}; "
          f"{len(train)} train problems for tuning")

    # Tune restart parameters on TRAIN scenes (2 runs per problem, resampled).
    tr_ids = [p for p in train.index if p in tr_runs]
    def tune(kind, grid):
        scores = {v: policy_cost(tr_ids, tr_runs, tr_solv, schedule(kind, v), rng).mean() for v in grid}
        return min(scores, key=scores.get), scores
    best_c, c_scores = tune("fixed", CUTOFFS)
    best_u, u_scores = tune("luby", UNITS)
    print(f"tuned on train: fixed cutoff {best_c:g} s, Luby unit {best_u:g} s")

    # Learned give-up (trained on train scenes, label: unsolved in the main root).
    gu = HistGradientBoostingClassifier(**HGB).fit(train[FEATURE_COLUMNS].to_numpy(float),
                                                  train["unsolved"].to_numpy())
    Xd = prob.loc[pids, FEATURE_COLUMNS].to_numpy(float)
    pu = gu.predict_proba(Xd)[:, 1]
    over = prob.loc[pids, "feat_time_ms"].to_numpy() / 1000
    single = schedule("fixed", TIMEOUT)
    # Give up when 20 * P(solvable) < expected cost of trying; P(fail) taken from the model.
    give = PENALTY * (1 - pu) < TIMEOUT * pu + PENALTY * pu

    results = {
        f"single {args.planner} 5 s": policy_cost(pids, dist_runs, dist_solv, single, rng),
        f"fixed-cutoff restarts ({best_c:g} s)": policy_cost(pids, dist_runs, dist_solv, schedule("fixed", best_c), rng),
        f"Luby restarts (unit {best_u:g} s)": policy_cost(pids, dist_runs, dist_solv, schedule("luby", best_u), rng),
        "learned give-up, single run": policy_cost(pids, dist_runs, dist_solv, single, rng, give, over),
        "learned give-up + Luby restarts": policy_cost(pids, dist_runs, dist_solv, schedule("luby", best_u), rng, give, over),
    }
    base = results[f"single {args.planner} 5 s"]
    scenes = prob.loc[pids, "scene_id"].to_numpy()
    summary = {"n_problems": len(pids), "runs_per_problem": n_reps, "planner": args.planner,
               "tuned_fixed_cutoff_s": best_c, "tuned_luby_unit_s": best_u,
               "train_scores_fixed": c_scores, "train_scores_luby": u_scores, "policies": {}}
    uniq, inverse = np.unique(scenes, return_inverse=True)
    counts = np.bincount(inverse)
    for name, cost in results.items():
        diffs = base - cost
        sums = np.bincount(inverse, weights=diffs)
        # Scene bootstrap, vectorised: resample scenes, mean over their problems.
        pick = rng.integers(len(uniq), size=(2000, len(uniq)))
        boot = sums[pick].sum(axis=1) / counts[pick].sum(axis=1)
        summary["policies"][name] = {"cost_per_100": 100 * cost.mean(),
                                     "saving_pct": 100 * (1 - cost.mean() / base.mean()),
                                     "saving_ci95_per_100": [100 * np.percentile(boot, 2.5),
                                                             100 * np.percentile(boot, 97.5)]}
        r = summary["policies"][name]
        print(f"{name:<38} {r['cost_per_100']:7.1f} s/100  saving {r['saving_pct']:5.1f}%  "
              f"CI {r['saving_ci95_per_100'][0]:.0f}..{r['saving_ci95_per_100'][1]:.0f}")
    out = REPO_ROOT / "results" / f"{dist_root.name}_restarts"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(summary, indent=1, default=float))
    print(f"wrote {out.relative_to(REPO_ROOT)}/metrics.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
