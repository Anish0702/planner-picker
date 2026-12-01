"""Pilot report: the two kill tests, plus the repeat-to-repeat noise ceiling.

Kill test A: is there headroom for choosing a planner per problem?
    gap = (SBS - oracle) / SBS on total time, where a run that fails costs the full
    timeout. The oracle picks the planner with the best *mean over repeats* per
    problem, not the luckiest single repeat, so noise cannot fake headroom.
    Reported over all problems, over solvable ones only, and with a perfect give-up
    (unsolved problems cost 0) to separate "pick better" from "stop earlier".

Kill test B: is the solve-time distribution degenerate?
    Each problem is banded by its best planner's mean time (<10 ms, 10-100 ms,
    0.1-1 s, 1 s-timeout, unsolved). If nearly everything sits in one band, or nothing
    comes near the timeout, there is little for a time regressor or a give-up rule
    to learn.

Writes results/<name>/summary.json and results/<name>/solve_times.png.

Run:  python scripts/07_pilot_report.py --data-root data/pilot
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

from src.config import load_config  # noqa: E402
from src.data.run_log import read_runs  # noqa: E402


def load_runs(data_root: Path) -> pd.DataFrame:
    df = pd.DataFrame(read_runs(data_root))
    df["solved_exact"] = df["solved_exact"].astype(int)
    df["time_s"] = df["time_s"].astype(float)
    df["repeat"] = df["repeat"].astype(int)
    return df


def cost_table(main: pd.DataFrame, timeout_s: float) -> pd.DataFrame:
    """problem x planner: mean over repeats of time, with a failure costing the timeout."""
    cost = np.where(main["solved_exact"] == 1, main["time_s"], timeout_s)
    return main.assign(cost=cost).pivot_table(index="problem_id", columns="planner",
                                              values="cost", aggfunc="mean")


def kill_test_a(cost: pd.DataFrame, solvable: pd.Index) -> dict:
    sbs = cost.sum().idxmin()
    sbs_total = cost[sbs].sum()
    oracle_total = cost.min(axis=1).sum()
    n = len(cost)
    on_solvable = cost.loc[solvable]
    sbs_solvable = on_solvable[sbs].sum()
    oracle_solvable = on_solvable.min(axis=1).sum()
    return {
        "sbs_planner": sbs,
        "sbs_total_s": round(float(sbs_total), 3),
        "oracle_total_s": round(float(oracle_total), 3),
        "gap_all": round(float((sbs_total - oracle_total) / sbs_total), 4),
        # The relative gap hides scale: this is what a perfect selector saves per
        # problem, which feature extraction + inference must cost less than.
        "sbs_mean_per_problem_ms": round(float(sbs_total / n * 1000), 2),
        "oracle_saving_per_problem_ms": round(float((sbs_total - oracle_total) / n * 1000), 2),
        "gap_solvable_only": round(float((sbs_solvable - oracle_solvable) / sbs_solvable), 4)
        if sbs_solvable > 0 else None,
        # Perfect give-up: unsolved problems cost 0. Splits the headroom into
        # "stop on hopeless problems" vs "also pick the right planner".
        "gap_sbs_plus_perfect_giveup": round(float((sbs_total - sbs_solvable) / sbs_total), 4),
        "gap_oracle_plus_perfect_giveup": round(float((sbs_total - oracle_solvable) / sbs_total), 4),
        "oracle_wins_by_planner": cost.loc[solvable].idxmin(axis=1).value_counts().to_dict(),
        "total_by_planner_s": cost.sum().round(3).to_dict(),
    }


DIFFICULTY_BANDS_S = [0.01, 0.1, 1.0]   # band edges on the best planner's mean time


def kill_test_b(main: pd.DataFrame, cost: pd.DataFrame, timeout_s: float) -> dict:
    """Problem difficulty = the best planner's mean cost (a failure costs the timeout).

    Banding on the best planner, not on every planner, so a problem is not called
    "hard" just because the slowest planner (RRT*) was slow on it.
    """
    best = cost.min(axis=1)
    edges = [0.0] + DIFFICULTY_BANDS_S + [timeout_s - 1e-9, np.inf]
    labels = ["<10ms", "10-100ms", "0.1-1s", f"1-{timeout_s:g}s", "unsolved"]
    bands = pd.cut(best, edges, labels=labels, right=False).value_counts().reindex(labels)
    solved_times = main.loc[main["solved_exact"] == 1, "time_s"]
    return {
        "n_problems": int(len(best)),
        "best_planner_time_bands": {k: int(v) for k, v in bands.items()},
        "best_planner_time_quantiles_s": {q: round(float(best.quantile(q)), 4)
                                          for q in (0.1, 0.5, 0.9, 0.99, 1.0)},
        "all_solved_runs_time_quantiles_s": {q: round(float(solved_times.quantile(q)), 4)
                                             for q in (0.1, 0.5, 0.9, 0.99, 1.0)},
    }


def feature_check_cost_ms(data_root: Path, n_problems: int = 60) -> dict:
    """Measured cost of the collision checks the cheap features need per problem:
    20 along the straight line + 20 perturbations at each end = 60 checks.

    This is only the collision-check part of feature extraction (it dominates; the
    rest is arithmetic plus one Jacobian). Full feature timing comes with the
    feature code in week 5.
    """
    import time

    import pybullet as p

    from src.data.problems import load_problems
    from src.sim.robot import is_valid, load_robot
    from src.sim.scene import Scene, add_floor, build_scene, clear_scene

    problems = load_problems(data_root / "problems" / "problems.parquet")[:: max(1, 300 // n_problems)]
    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, REPO_ROOT / "robot" / "mycobot_280_pi.urdf")
        add_floor(client, robot)
        rng = np.random.default_rng(0)
        times, bodies, scene_id = [], [], None
        for prob in problems:
            if prob["scene_id"] != scene_id:
                clear_scene(client, bodies)
                scene_id = prob["scene_id"]
                bodies = build_scene(client, Scene.load(data_root / "scenes" / f"{scene_id}.json"))
            start, goal = np.array(prob["start_q"]), np.array(prob["goal_q"])
            line = [start + t * (goal - start) for t in np.linspace(0, 1, 20)]
            near = [q + rng.normal(0, 0.1, 6) for q in (start, goal) for _ in range(20)]
            began = time.perf_counter()
            for q in line + near:
                is_valid(robot, np.clip(q, robot.lower, robot.upper).tolist())
            times.append((time.perf_counter() - began) * 1000)
    finally:
        p.disconnect(client)
    return {"n_problems": len(times), "median_ms": round(float(np.median(times)), 2),
            "p90_ms": round(float(np.percentile(times, 90)), 2)}


def by_difficulty(data_root: Path, cost: pd.DataFrame, timeout_s: float) -> dict | None:
    """Best-planner time bands per difficulty level, if the data root has scene_levels.json."""
    path = data_root / "scene_levels.json"
    if not path.exists():
        return None
    scene_level = {sid: v["level"] for sid, v in json.loads(path.read_text())["scenes"].items()}
    best = cost.min(axis=1)
    level = best.index.str.rsplit("-", n=1).str[0].map(scene_level)
    edges = [0.0] + DIFFICULTY_BANDS_S + [timeout_s - 1e-9, np.inf]
    labels = ["<10ms", "10-100ms", "0.1-1s", f"1-{timeout_s:g}s", "unsolved"]
    out = {}
    for name, grp in best.groupby(level):
        bands = pd.cut(grp, edges, labels=labels, right=False).value_counts().reindex(labels)
        out[name] = {"problems": int(len(grp)), **{k: int(v) for k, v in bands.items()}}
    return out


def repeat_noise(main: pd.DataFrame) -> dict:
    """How much the same planner disagrees with itself on the same problem."""
    wide = main.pivot_table(index=["problem_id", "planner"], columns="repeat",
                            values=["time_s", "solved_exact"])
    both = (wide["solved_exact"] == 1).all(axis=1)
    log_diff = (np.log10(wide["time_s"][0]) - np.log10(wide["time_s"][1])).abs()[both]
    disagree = (wide["solved_exact"][0] != wide["solved_exact"][1])
    out = {}
    for planner in sorted(main["planner"].unique()):
        sel = log_diff.xs(planner, level="planner")
        out[planner] = {
            "median_abs_log10_diff": round(float(sel.median()), 3) if len(sel) else None,
            "success_disagreements": int(disagree.xs(planner, level="planner").sum()),
        }
    return out


def plot_solve_times(main: pd.DataFrame, timeout_s: float, path: Path) -> None:
    """Small multiples: one panel per planner, same log-time axis, one hue."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    series, surface, ink, muted, grid = "#2a78d6", "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    planners = sorted(main["planner"].unique())
    bins = np.logspace(-3, np.log10(timeout_s), 31)
    fig, axes = plt.subplots(len(planners), 1, figsize=(7, 1.6 * len(planners)),
                             sharex=True, facecolor=surface)
    for ax, planner in zip(axes, planners):
        runs = main[main["planner"] == planner]
        solved = runs.loc[runs["solved_exact"] == 1, "time_s"]
        ax.set_facecolor(surface)
        ax.hist(solved, bins=bins, color=series, edgecolor=surface, linewidth=1.0)
        ax.axvline(timeout_s, color=muted, linewidth=1, linestyle=(0, (3, 3)))
        unsolved = int((runs["solved_exact"] == 0).sum())
        ax.text(0.93, 0.85, f"{unsolved}/{len(runs)} runs unsolved at {timeout_s:g} s",
                transform=ax.transAxes, ha="right", va="top", fontsize=8, color=muted)
        ax.set_title(planner, loc="left", fontsize=9, color=ink, pad=2)
        ax.set_xscale("log")
        ax.grid(axis="y", color=grid, linewidth=0.6)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(grid)
        ax.tick_params(colors=muted, labelsize=8)
        ax.set_ylabel("runs", fontsize=8, color=muted)
    axes[-1].set_xlabel("time to first exact solution (s, log scale) — solved runs only",
                        fontsize=8, color=muted)
    fig.suptitle("Pilot: solve-time distribution per planner", x=0.02, ha="left",
                 fontsize=10, color=ink)
    fig.tight_layout()
    fig.savefig(path, dpi=130, facecolor=surface)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    args = parser.parse_args()
    data_root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    out_dir = REPO_ROOT / "results" / data_root.name
    out_dir.mkdir(parents=True, exist_ok=True)

    config = load_config()
    runs = load_runs(data_root)
    main_runs = runs[runs["stage"] == "main"]
    retry_runs = runs[runs["stage"] == "retry"]

    cost = cost_table(main_runs, config.timeout_s)
    solvable = cost.index[main_runs.groupby("problem_id")["solved_exact"].max()
                          .reindex(cost.index) == 1]
    retried = retry_runs["problem_id"].unique()
    rescued = retry_runs.groupby("problem_id")["solved_exact"].max()

    summary = {
        "data_root": str(data_root.relative_to(REPO_ROOT)),
        "n_runs": {"main": len(main_runs), "retry": len(retry_runs)},
        "machines": sorted(runs["machine"].unique()),
        "git_commits": sorted(runs["git_commit"].unique()),
        "n_workers": sorted(runs["n_workers"].unique()),
        "kill_test_a": kill_test_a(cost, solvable),
        "kill_test_b": kill_test_b(main_runs, cost, config.timeout_s),
        "feature_collision_checks_cost": feature_check_cost_ms(data_root),
        "unsolved_within_budget": {
            "unsolved_in_main": len(retried),
            "solved_by_20s_retry": int(rescued.sum()) if len(rescued) else 0,
            "still_unsolved": int((rescued == 0).sum()) if len(rescued) else 0,
        },
        "success_rate_by_planner": main_runs.groupby("planner")["solved_exact"].mean().round(4).to_dict(),
        "median_solved_time_ms_by_planner": (main_runs[main_runs["solved_exact"] == 1]
                                             .groupby("planner")["time_s"].median()
                                             .mul(1000).round(2).to_dict()),
        "repeat_noise": repeat_noise(main_runs),
        "by_difficulty_level": by_difficulty(data_root, cost, config.timeout_s),
        "by_family": {
            fam: {"problems": int(grp["problem_id"].nunique()),
                  "unsolved_frac": round(float((grp.groupby("problem_id")["solved_exact"].max() == 0).mean()), 4)}
            for fam, grp in main_runs.assign(family=main_runs["scene_id"].str.split("-").str[0])
                                     .groupby("family")
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    plot_solve_times(main_runs, config.timeout_s, out_dir / "solve_times.png")
    print(json.dumps(summary, indent=2, default=str))
    print(f"\nwrote {out_dir.relative_to(REPO_ROOT)}/summary.json and solve_times.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
