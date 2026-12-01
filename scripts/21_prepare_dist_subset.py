"""Prepare the distribution-subset data root from a finished main root.

configs/split_v1.json froze 100 test scenes (dist_subset_scenes) before any run; they get
12 repeats per (problem, planner) so per-problem solve-time distributions can be estimated
and restart strategies (Luby, fixed cutoff) simulated. This script builds the root:

  <dest>/scenes/            copies of the subset's scene JSONs
  <dest>/problems/          problems.parquet restricted to those scenes
  <dest>/runs/runs-copied-from-<src>.csv
                            the subset's existing main-stage rows (repeats 0-1), byte-for-
                            byte except path_file, which is re-pointed at the source root

Then the runner adds repeats 2-11 only (same run_seed scheme, so no repeat is duplicated):
    python scripts/06_run_batch.py --data-root <dest> --config configs/generation_v1_dist.json --no-retry

Refuses to run unless every subset problem has all its main-stage rows in the source root.

Run:  python scripts/21_prepare_dist_subset.py --src data/ml6b --dest data/ml6b_dist
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import load_config  # noqa: E402
from src.data.problems import load_problems, save_problems  # noqa: E402
from src.data.run_log import RUN_COLUMNS, read_runs  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", type=Path, required=True)
    parser.add_argument("--dest", type=Path, required=True)
    args = parser.parse_args()
    src = args.src if args.src.is_absolute() else REPO_ROOT / args.src
    dest = args.dest if args.dest.is_absolute() else REPO_ROOT / args.dest
    if (dest / "problems" / "problems.parquet").exists():
        print(f"{dest.name} already prepared; nothing to do")
        return 0

    split = json.loads((REPO_ROOT / "configs" / "split_v1.json").read_text())
    scenes = set(split["dist_subset_scenes"])
    problems = [p for p in load_problems(src / "problems" / "problems.parquet")
                if p["scene_id"] in scenes]
    wanted = {p["problem_id"] for p in problems}

    main_cfg = load_config()
    expected = len(main_cfg.planners) * main_cfg.repeats
    rows = [r for r in read_runs(src) if r["problem_id"] in wanted and r["stage"] == "main"]
    have = Counter(r["problem_id"] for r in rows)
    missing = [pid for pid in wanted if have[pid] < expected]
    if missing:
        print(f"ERROR: {len(missing)} of {len(wanted)} subset problems lack their {expected} "
              f"main rows in {src.name}; finish the main run first")
        return 1

    (dest / "scenes").mkdir(parents=True, exist_ok=True)
    for sid in sorted(scenes):
        shutil.copy2(src / "scenes" / f"{sid}.json", dest / "scenes" / f"{sid}.json")
    save_problems(problems, dest / "problems" / "problems.parquet")

    (dest / "runs").mkdir(exist_ok=True)
    rel = Path("..") / src.name
    with open(dest / "runs" / f"runs-copied-from-{src.name}.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=RUN_COLUMNS)
        writer.writeheader()
        for r in rows:
            if r["path_file"]:
                r = {**r, "path_file": (rel / r["path_file"]).as_posix()}
            writer.writerow(r)
    (dest / "SOURCE.txt").write_text(
        f"Prepared by scripts/21_prepare_dist_subset.py from {src.name}: {len(scenes)} scenes, "
        f"{len(problems)} problems, {len(rows)} copied main rows (repeats 0-1). path_file of "
        f"copied rows points into ../{src.name}/paths.\n")
    print(f"prepared {dest.relative_to(REPO_ROOT)}: {len(scenes)} scenes, {len(problems)} problems, "
          f"{len(rows)} copied rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
