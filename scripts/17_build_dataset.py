"""Turn logged runs into the ML tables: features + labels, one row per problem.

Only problems whose 10 main runs (5 planners x 2 repeats) are all logged are used.
Writes <data-root>/processed/:
  features.parquet     problem_id, scene_id, family, split, feature columns, feat_time_ms
  per_planner.parquet  problem x planner: n_solved, success_rate, median_time_s (censored)
  per_problem.parquet  features + unsolved (no main run solved), best_planner, oracle_s

Label note: ML-6b has no retry stage yet, so `unsolved` means "no planner solved it in
any of its 10 x 5 s runs". It is a timeout proxy, not a proof of infeasibility.

Run:  python scripts/17_build_dataset.py --data-root data/ml6b
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pybullet as p

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import load_config  # noqa: E402
from src.data.problems import load_problems  # noqa: E402
from src.data.run_log import read_runs  # noqa: E402
from src.features.cheap import problem_features, scene_features  # noqa: E402
from src.sim.robot import load_robot  # noqa: E402
from src.sim.scene import Scene, add_floor, build_scene, clear_scene  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"


def retry_outcomes(runs: pd.DataFrame) -> pd.DataFrame:
    """Per problem that reached the retry stage: did any 20 s retry run solve it?"""
    retry = runs[runs["stage"] == "retry"]
    if retry.empty:
        return pd.DataFrame(columns=["retried", "solved_in_retry"])
    return pd.DataFrame({"retried": 1, "solved_in_retry":
                         retry.groupby("problem_id")["solved_exact"].apply(lambda s: int((s == "1").any()))})


def label_tables(runs: pd.DataFrame, timeout_s: float, expected: int):
    retry = retry_outcomes(runs)
    runs = runs[runs["stage"] == "main"].copy()
    runs["solved"] = (runs["solved_exact"] == "1").astype(int)
    runs["time_s"] = runs["time_s"].astype(float)
    # Censor: a failed run counts as the full timeout.
    runs["cost_s"] = np.where(runs["solved"] == 1, runs["time_s"], timeout_s)
    complete = runs.groupby("problem_id").size()
    keep = complete[complete == expected].index
    runs = runs[runs["problem_id"].isin(keep)]

    per_planner = runs.groupby(["problem_id", "planner"]).agg(
        n_solved=("solved", "sum"), success_rate=("solved", "mean"),
        median_time_s=("cost_s", "median"), mean_cost_s=("cost_s", "mean")).reset_index()
    cost = per_planner.pivot(index="problem_id", columns="planner", values="mean_cost_s")
    per_problem = pd.DataFrame({
        "unsolved": (runs.groupby("problem_id")["solved"].sum() == 0).astype(int),
        "best_planner": cost.idxmin(axis=1),
        "oracle_s": cost.min(axis=1),
    })
    # Retry stage (20 s per planner, only for problems no main run solved): refines the
    # timeout-proxy label. unsolved_after_retry = 1 only if the retry ran and failed too.
    per_problem = per_problem.join(retry, how="left").fillna({"retried": 0, "solved_in_retry": 0})
    per_problem["unsolved_after_retry"] = ((per_problem["unsolved"] == 1)
                                           & (per_problem["retried"] == 1)
                                           & (per_problem["solved_in_retry"] == 0)).astype(int)
    return per_planner, per_problem, runs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=None,
                        help="generation config the root was run with (default generation_v1)")
    args = parser.parse_args()
    root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    config = load_config(args.config if args.config is None or args.config.is_absolute()
                         else REPO_ROOT / args.config) if args.config else load_config()
    expected = len(config.planners) * config.repeats

    per_planner, per_problem, runs = label_tables(pd.DataFrame(read_runs(root)),
                                                  config.timeout_s, expected)
    test_scenes = set(json.loads((REPO_ROOT / "configs" / "split_v1.json").read_text())["test_scenes"])
    problems = {pr["problem_id"]: pr for pr in load_problems(root / "problems" / "problems.parquet")}
    wanted = sorted(per_problem.index, key=lambda pid: problems[pid]["scene_id"])
    print(f"{len(wanted)} complete problems ({expected} main runs each)")

    client = p.connect(p.DIRECT)
    rows = []
    try:
        robot = load_robot(client, URDF)
        add_floor(client, robot)
        rng = np.random.default_rng(0)
        bodies, scene = [], None
        for i, pid in enumerate(wanted):
            problem = problems[pid]
            if scene is None or scene.scene_id != problem["scene_id"]:
                clear_scene(client, bodies)
                scene = Scene.load(root / "scenes" / f"{problem['scene_id']}.json")
                bodies = build_scene(client, scene)
            rows.append({"problem_id": pid, "scene_id": scene.scene_id, "family": scene.family,
                         "split": "test" if scene.scene_id in test_scenes else "train",
                         "generation_mode": problem["generation_mode"],
                         **scene_features(scene), **problem_features(robot, problem, rng)})
            if (i + 1) % 500 == 0:
                print(f"  {i + 1}/{len(wanted)}", flush=True)
    finally:
        p.disconnect(client)

    features = pd.DataFrame(rows)
    out = root / "processed"
    out.mkdir(exist_ok=True)
    features.to_parquet(out / "features.parquet", index=False)
    per_planner.to_parquet(out / "per_planner.parquet", index=False)
    features.merge(per_problem, left_on="problem_id", right_index=True).to_parquet(
        out / "per_problem.parquet", index=False)
    runs.to_parquet(out / "main_runs.parquet", index=False)
    print(f"wrote {out.relative_to(REPO_ROOT)}: {len(features)} problems, "
          f"{features['scene_id'].nunique()} scenes, test {int((features['split'] == 'test').sum())}, "
          f"unsolved {int(per_problem['unsolved'].sum())}, "
          f"feature time median {features['feat_time_ms'].median():.1f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
