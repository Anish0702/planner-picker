"""Planning problems: a start and a goal configuration inside one scene.

Problems are generated once, up front, and written to problems.parquet before any
planner runs. The batch runner only reads that file, so a restart never changes
which problems exist.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.ik import sample_ik_goal
from src.sim.robot import Robot, is_valid
from src.sim.scene import Scene

PROBLEM_COLUMNS = ["problem_id", "scene_id", "start_q", "goal_q",
                   "generation_mode", "ik_residual_m", "seed"]


def sample_valid_config(robot: Robot, rng: np.random.Generator,
                        max_tries: int = 10_000) -> list[float]:
    """Uniform inside the joint limits, rejected until collision-free.

    Assumes the scene is already built in the robot's PyBullet client.
    """
    for _ in range(max_tries):
        q = rng.uniform(robot.lower, robot.upper).tolist()
        if is_valid(robot, q):
            return q
    raise RuntimeError(f"no valid configuration in {max_tries} samples; scene too cluttered?")


def random_joint_problems(robot: Robot, scene_id: str, n: int, seed: int) -> list[dict]:
    """Pilot-style problems: start and goal both uniform random valid configurations.

    One seed per problem (derived from the scene seed) so any single problem can be
    regenerated without regenerating its neighbours.
    """
    problems = []
    for k in range(n):
        problem_seed = seed * 1000 + k
        rng = np.random.default_rng(problem_seed)
        problems.append({
            "problem_id": f"{scene_id}-p{k:03d}",
            "scene_id": scene_id,
            "start_q": sample_valid_config(robot, rng),
            "goal_q": sample_valid_config(robot, rng),
            "generation_mode": "random_joint",
            "ik_residual_m": None,
            "seed": problem_seed,
        })
    return problems


MIN_PAIR_DISTANCE_M = 0.08   # ik_pair: start and goal flange targets at least this far apart


def ik_pose_problems(robot: Robot, scene: Scene, n: int, floor_top: float,
                     rejected: Counter | None = None, n_target_objects: int | None = None,
                     pair_every: int = 0) -> tuple[list[dict], dict[str, dict]]:
    """Main-run problems: goal = IK config with the flange next to one of the scene's objects.

    Targets come only from the first `n_target_objects` objects (the family's own layout,
    see generators.base_object_count); all objects still count as obstacles.

    Starts: by default a random valid config, with the same seeding and start draw as
    random_joint_problems on purpose (same id = same start, a clean paired comparison).
    With pair_every=2, every second problem ("ik_pair") starts from an IK pose too, like
    a pick-to-place move. Random starts can sit in disconnected pockets that a real
    robot, which starts where it last stopped, rarely is in (pilot v3: ~60% of give-up
    cases followed the start).

    Returns (problems, target records by problem_id for the ik_targets.json sidecar).
    `rejected`, if given, collects why IK targets were thrown away, plus "goals".
    Raises NoIKGoal (src.data.ik) if a goal can't be found; the caller rejects the scene.
    """
    targets_from = scene.objects[:n_target_objects] if n_target_objects else scene.objects
    problems, targets = [], {}
    for k in range(n):
        problem_seed = scene.seed * 1000 + k
        rng = np.random.default_rng(problem_seed)
        paired = pair_every > 0 and k % pair_every == pair_every - 1
        start_record = None
        if paired:
            start, _, why, start_record = sample_ik_goal(robot, targets_from, rng, floor_top)
            if rejected is not None:
                rejected.update(why)
        else:
            start = sample_valid_config(robot, rng)
        for _ in range(20):
            goal, residual, why, record = sample_ik_goal(robot, targets_from, rng, floor_top)
            if rejected is not None:
                rejected.update(why)
            if start_record is None or np.linalg.norm(
                    np.subtract(record["target"], start_record["target"])) >= MIN_PAIR_DISTANCE_M:
                break
        if rejected is not None:
            rejected["goals"] += 1
        problem_id = f"{scene.scene_id}-p{k:03d}"
        targets[problem_id] = {**record, "start_target": start_record}
        problems.append({
            "problem_id": problem_id,
            "scene_id": scene.scene_id,
            "start_q": start,
            "goal_q": goal,
            "generation_mode": "ik_pair" if paired else "ik_pose",
            "ik_residual_m": residual,
            "seed": problem_seed,
        })
    return problems, targets


def save_problems(problems: list[dict], path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(problems, columns=PROBLEM_COLUMNS).to_parquet(path, index=False)


def load_problems(path: str | Path) -> list[dict]:
    df = pd.read_parquet(path)
    records = df.to_dict("records")
    for r in records:
        r["start_q"] = [float(x) for x in r["start_q"]]
        r["goal_q"] = [float(x) for x in r["goal_q"]]
    return records
