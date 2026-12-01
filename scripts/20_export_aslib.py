"""Export a data root as an ASlib algorithm-selection scenario (classic v1 file layout).

ASlib is the standard benchmark format of the algorithm-selection community (Bischl et
al., AIJ 2016). Exporting to it lets selectors built for SAT/CSP be run on motion
planning unchanged, and puts our numbers on the same SBS/VBS/PAR10/closed-gap footing.

Files written to <data-root>/aslib/<scenario_id>/:
  description.txt        scenario metadata (cutoff 5 s, runtime, minimise)
  algorithm_runs.arff    problem x planner x repetition: runtime, ok/timeout
  feature_values.arff    the cheap features (src/features/cheap.py)
  feature_costs.arff     measured feature-extraction time per problem (seconds)
  feature_runstatus.arff all ok
  cv.arff                10 folds, grouped by scene (a scene never spans two folds)

Notes kept in description.txt: the frozen test scenes of configs/split_v1.json are a
separate, stricter split; "timeout" is the 5 s cap, not a proof of infeasibility.

Run:  python scripts/20_export_aslib.py --data-root data/ml6b
"""

from __future__ import annotations

import argparse
import sys
import zlib
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import load_config  # noqa: E402
from src.features.cheap import FEATURE_COLUMNS  # noqa: E402


def arff(path: Path, relation: str, attributes: list[tuple[str, str]], rows) -> None:
    with open(path, "w", newline="\n") as f:
        f.write(f"@RELATION {relation}\n\n")
        for name, kind in attributes:
            f.write(f"@ATTRIBUTE {name} {kind}\n")
        f.write("\n@DATA\n")
        for row in rows:
            f.write(",".join(str(v) for v in row) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--scenario-id", default="MOTIONPLAN-MYCOBOT280-OMPL5")
    args = parser.parse_args()
    root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    config = load_config()
    out = root / "aslib" / args.scenario_id
    out.mkdir(parents=True, exist_ok=True)

    feats = pd.read_parquet(root / "processed" / "features.parquet")
    runs = pd.read_parquet(root / "processed" / "main_runs.parquet")
    planners = list(config.planners)

    arff(out / "algorithm_runs.arff", "ALGORITHM_RUNS",
         [("instance_id", "STRING"), ("repetition", "NUMERIC"), ("algorithm", "STRING"),
          ("runtime", "NUMERIC"), ("runstatus", "{ok,timeout,memout,not_applicable,crash,other}")],
         ((r.problem_id, int(r.repeat) + 1, r.planner,
           f"{(r.time_s if r.solved else config.timeout_s):.6f}", "ok" if r.solved else "timeout")
          for r in runs.itertuples()))

    arff(out / "feature_values.arff", "FEATURE_VALUES",
         [("instance_id", "STRING"), ("repetition", "NUMERIC")]
         + [(c, "NUMERIC") for c in FEATURE_COLUMNS],
         ((r["problem_id"], 1, *[f"{float(r[c]):.6g}" for c in FEATURE_COLUMNS])
          for _, r in feats.iterrows()))

    arff(out / "feature_costs.arff", "FEATURE_COSTS",
         [("instance_id", "STRING"), ("repetition", "NUMERIC"), ("all", "NUMERIC")],
         ((r.problem_id, 1, f"{r.feat_time_ms / 1000:.6f}") for r in feats.itertuples()))

    arff(out / "feature_runstatus.arff", "FEATURE_RUNSTATUS",
         [("instance_id", "STRING"), ("repetition", "NUMERIC"),
          ("all", "{ok,timeout,memout,presolved,crash,other,unknown}")],
         ((pid, 1, "ok") for pid in feats["problem_id"]))

    # Scene-grouped folds: crc32 of the scene id, so a scene is never split across folds.
    arff(out / "cv.arff", "CV_" + args.scenario_id,
         [("instance_id", "STRING"), ("repetition", "NUMERIC"), ("fold", "NUMERIC")],
         ((r.problem_id, 1, zlib.crc32(r.scene_id.encode()) % 10 + 1) for r in feats.itertuples()))

    features_list = "\n".join(f"  - {c}" for c in FEATURE_COLUMNS)
    planners_list = "\n".join(f"  - {p}" for p in planners)
    (out / "description.txt").write_text(
        f"scenario_id: {args.scenario_id}\n"
        "performance_measures:\n  - runtime\n"
        "maximize:\n  - false\n"
        "performance_type:\n  - runtime\n"
        f"algorithm_cutoff_time: {config.timeout_s}\n"
        "algorithm_cutoff_memory: '?'\n"
        "features_cutoff_time: '?'\n"
        "features_cutoff_memory: '?'\n"
        f"features_deterministic:\n{features_list}\n"
        "features_stochastic: ''\n"
        "algorithms_deterministic: ''\n"
        f"algorithms_stochastic:\n{planners_list}\n"
        "number_of_feature_steps: 1\n"
        "default_steps:\n  - all\n"
        f"feature_steps:\n  all:\n    provides:\n{features_list.replace('  -', '      -')}\n"
        "# Motion planning for a myCobot 280 Pi (6-DOF) in simulated workcells, OMPL 2.0.1\n"
        "# planners with default parameters, PyBullet collision checking, 1 CPU core per run.\n"
        "# Instances = (scene, start, goal); timeout = 5 s cap, not a proof of infeasibility.\n"
        "# Stricter held-out split: configs/split_v1.json (test scenes frozen before any run).\n")
    print(f"wrote {out.relative_to(REPO_ROOT)}: {feats['problem_id'].nunique()} instances, "
          f"{len(planners)} algorithms, {len(runs)} runs, {len(FEATURE_COLUMNS)} features")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
