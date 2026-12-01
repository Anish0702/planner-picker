"""Generate scenes and random-joint problems, before any planner runs.

For each family and scene index, try seeds until a scene passes check_scene (base clear,
at least 5% free space), save its JSON, and sample problems in it. All problems go into
one problems.parquet. The batch runner only reads these files.

Pilot (kill tests A and B, ~300 problems):
    python scripts/05_generate_problems.py --data-root data/pilot --scenes-per-family 15 --problems-per-scene 10

Pilot v2 (difficulty knobs, equal weights = levels cycled by scene index; see configs/difficulty_v2.json):
    python scripts/05_generate_problems.py --data-root data/pilot_v2 --scenes-per-family 16 --problems-per-scene 10 --difficulty configs/difficulty_v2.json

Pilot v3 (weighted level mix + IK goals; the random_joint twin on the same scenes isolates
the effect of IK goals, since scenes and starts depend only on the seeds):
    python scripts/05_generate_problems.py --data-root data/pilot_v3_ik --scenes-per-family 10 --problems-per-scene 8 --difficulty configs/difficulty_v3.json --generation-mode ik_pose
    python scripts/05_generate_problems.py --data-root data/pilot_v3_rj --scenes-per-family 10 --problems-per-scene 8 --difficulty configs/difficulty_v3.json

The level used for each scene goes to <data-root>/scene_levels.json, and in ik_pose mode the
IK target of each goal (point, box, face, standoff, flange orientation) to
<data-root>/ik_targets.json. Scene JSONs and problems.parquet keep schema v1 unchanged.

Main-run style goals (flange next to a box, IK + FK residual check, see src/data/ik.py):
    python scripts/05_generate_problems.py --data-root data/dev/ik --scenes-per-family 2 --generation-mode ik_pose

Run:  python scripts/05_generate_problems.py --data-root data/dev/gen --scenes-per-family 2
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

import pybullet as p

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.data.ik import NoIKGoal  # noqa: E402
from src.data.problems import ik_pose_problems, random_joint_problems, save_problems  # noqa: E402
from src.sim.generators import (  # noqa: E402
    V1, Difficulty, base_object_count, check_scene, generate_scene, level_schedule, scene_seed,
)
from src.sim.robot import load_robot  # noqa: E402
from src.sim.scene import add_floor, build_scene, clear_scene  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"


def load_levels(path: Path | None) -> tuple[list[Difficulty], list[float]]:
    """Levels and their weights (equal if the config has no 'weights' list)."""
    if path is None:
        return [V1], [1.0]
    path = path if path.is_absolute() else REPO_ROOT / path
    config = json.loads(path.read_text())
    levels = [Difficulty.from_dict(d) for d in config["levels"]]
    weights = config.get("weights", [1.0] * len(levels))
    if len(weights) != len(levels):
        raise ValueError(f"{path}: {len(weights)} weights for {len(levels)} levels")
    return levels, weights


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--families", nargs="+", default=["table", "shelf"])
    parser.add_argument("--scenes-per-family", type=int, default=15)
    parser.add_argument("--problems-per-scene", type=int, default=10)
    parser.add_argument("--max-attempts", type=int, default=50)
    parser.add_argument("--difficulty", type=Path, default=None,
                        help="json with a 'levels' list (+ optional 'weights'); default v1 only")
    parser.add_argument("--generation-mode", choices=["random_joint", "ik_pose", "ik_mixed"],
                        default="random_joint",
                        help="ik_mixed: IK goals, and every second problem an IK start too")
    args = parser.parse_args()
    levels, weights = load_levels(args.difficulty)
    ik_mode = args.generation_mode in ("ik_pose", "ik_mixed")
    schedule = level_schedule(weights, args.scenes_per_family)

    data_root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    problems_path = data_root / "problems" / "problems.parquet"
    if problems_path.exists():
        print(f"ERROR: {problems_path} exists. Problems are never overwritten; "
              "pick a new --data-root.")
        return 1
    scenes_dir = data_root / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, URDF)
        _, floor_top = add_floor(client, robot)

        problems: list[dict] = []
        scene_levels: dict[str, dict] = {}
        ik_targets: dict[str, dict] = {}
        for family in args.families:
            rejected: Counter[str] = Counter()
            ik_counts: Counter[str] = Counter()
            free_fractions = []
            for index in range(args.scenes_per_family):
                level = levels[schedule[index]]
                for attempt in range(args.max_attempts):
                    scene = generate_scene(family, index, scene_seed(family, index, attempt),
                                           floor_top, level)
                    bodies = build_scene(client, scene)
                    ok, free, reason = check_scene(robot, bodies, seed=scene.seed)
                    n_base = base_object_count(family, scene.seed, floor_top)
                    if ok and ik_mode:
                        # A scene where no face gives a valid IK goal is rejected like
                        # any other bad scene, and counted, since it shifts the mix.
                        try:
                            new, targets = ik_pose_problems(
                                robot, scene, args.problems_per_scene, floor_top, ik_counts,
                                n_target_objects=n_base,
                                pair_every=2 if args.generation_mode == "ik_mixed" else 0)
                        except NoIKGoal:
                            ok, reason = False, "no ik goal"
                    elif ok:
                        new, targets = random_joint_problems(robot, scene.scene_id,
                                                             args.problems_per_scene,
                                                             scene.seed), {}
                    if ok:
                        scene.save(scenes_dir)
                        problems += new
                        ik_targets.update(targets)
                        free_fractions.append(free)
                        scene_levels[scene.scene_id] = {"level": level.name,
                                                        "free_fraction": round(free, 4),
                                                        "attempt": attempt,
                                                        "n_base_objects": n_base}
                    clear_scene(client, bodies)
                    if ok:
                        break
                    rejected[reason.split(" of ")[0] if "free" in reason else reason] += 1
                else:
                    print(f"ERROR: {family}-{index:05d}: no valid scene in "
                          f"{args.max_attempts} attempts")
                    return 1
            print(f"{family}: {len(free_fractions)} scenes, free space median "
                  f"{statistics.median(free_fractions):.1%} "
                  f"(min {min(free_fractions):.1%}), rejected attempts: {dict(rejected) or 0}")
            if ik_mode:
                tried = sum(ik_counts.values())
                print(f"{family} {args.generation_mode}: {ik_counts['goals']} goals from {tried} targets "
                      f"({ik_counts['goals'] / max(tried, 1):.1%} accepted), "
                      f"rejected: {dict(ik_counts - Counter(goals=ik_counts['goals']))}")

        if ik_mode:
            residuals = [pr["ik_residual_m"] * 1000 for pr in problems]
            print(f"ik_pose: {len(problems)} goals, FK residual median "
                  f"{statistics.median(residuals):.3f} mm (max {max(residuals):.3f} mm)")
            (data_root / "ik_targets.json").write_text(json.dumps(ik_targets, indent=1))
        save_problems(problems, problems_path)
        (data_root / "scene_levels.json").write_text(json.dumps(
            {"levels": [lv.to_dict() for lv in levels], "weights": weights,
             "scenes": scene_levels}, indent=1))
        print(f"wrote {len(problems)} problems to {problems_path.relative_to(REPO_ROOT)}")
        return 0
    finally:
        p.disconnect(client)


if __name__ == "__main__":
    raise SystemExit(main())
