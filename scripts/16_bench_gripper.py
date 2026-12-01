"""How much does the gripper (and a held object) slow the collision check down?

Same scenes, same 3000 random configurations, three robot models:
  arm      robot/mycobot_280_pi.urdf (the v1 planning model)
  gripper  robot/mycobot_280_pi_gripper.urdf, nothing held
  held     the gripper model holding a 25 x 25 x 50 mm block (ML v2 design, section 4)

Scenes are pilot-style table and shelf scenes from the generator (with the floor), so
the rate reflects what a planner sees. Single-threaded; run it on a quiet machine.

Run (WSL):  python scripts/16_bench_gripper.py [--scenes 3] [--checks 3000]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pybullet as p

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.sim.generators import generate_scene, scene_seed  # noqa: E402
from src.sim.robot import attach_held, centred_grasp, is_valid, load_robot  # noqa: E402
from src.sim.scene import FLOOR_TOP_Z, add_floor, build_scene  # noqa: E402

ARM = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"
GRIPPER = REPO_ROOT / "robot" / "mycobot_280_pi_gripper.urdf"
TALL_BLOCK = (0.025, 0.025, 0.050)


def rate(urdf: Path, scene, configs, hold: bool) -> tuple[float, float]:
    """(checks per second, fraction valid) in a fresh client."""
    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, urdf)
        add_floor(client, robot)
        build_scene(client, scene)
        if hold:
            attach_held(robot, TALL_BLOCK, *centred_grasp(TALL_BLOCK))
        start = time.perf_counter()
        valid = sum(is_valid(robot, q) for q in configs)
        return len(configs) / (time.perf_counter() - start), valid / len(configs)
    finally:
        p.disconnect(client)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenes", type=int, default=3, help="scenes per family")
    parser.add_argument("--checks", type=int, default=3000)
    args = parser.parse_args()

    client = p.connect(p.DIRECT)
    arm = load_robot(client, ARM)
    lower, upper = arm.lower, arm.upper           # identical for the gripper model
    p.disconnect(client)

    variants = [("arm", ARM, False), ("gripper", GRIPPER, False), ("held", GRIPPER, True)]
    totals = {name: [] for name, _, _ in variants}
    print(f"{'scene':<14}" + "".join(f"{name:>20}" for name, _, _ in variants))
    for family in ("table", "shelf"):
        for index in range(args.scenes):
            scene = generate_scene(family, index, scene_seed(family, index, 0), FLOOR_TOP_Z)
            rng = np.random.default_rng(index)
            configs = rng.uniform(lower, upper, size=(args.checks, 6)).tolist()
            row = f"{scene.scene_id:<14}"
            for name, urdf, hold in variants:
                checks, valid = rate(urdf, scene, configs, hold)
                totals[name].append(checks)
                row += f"{checks:>11,.0f}/s {valid:>5.1%}"
            print(row)

    base = np.median(totals["arm"])
    print("\nmedian checks/s: " + ", ".join(
        f"{name} {np.median(v):,.0f} ({np.median(v) / base:.2f}x arm)" for name, v in totals.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
