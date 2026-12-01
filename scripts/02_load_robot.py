"""Load the myCobot, sanity-check the collision checker, and measure how fast it runs.

The rate at the bottom is the number that decides the size of the whole dataset, so
it is measured on the real robot with a real obstacle rather than on a stand-in.

Run:  python scripts/02_load_robot.py
"""

from __future__ import annotations

import random
import sys
import time
from pathlib import Path

import pybullet as p

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.sim.robot import Robot, in_collision, is_valid, load_robot, set_config  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"


def add_box(client: int, half_extents, position) -> int:
    """A plain box obstacle. Primitives are far cheaper to collide against than meshes."""
    shape = p.createCollisionShape(
        p.GEOM_BOX, halfExtents=half_extents, physicsClientId=client
    )
    return p.createMultiBody(
        baseCollisionShapeIndex=shape, basePosition=position, physicsClientId=client
    )


def describe(robot: Robot) -> None:
    print(f"DOF: {robot.dof}")
    for name, low, high in zip(robot.joint_names, robot.lower, robot.upper):
        print(f"  {name:<24} [{low:+.4f}, {high:+.4f}] rad")


def check_home_is_free(robot: Robot) -> bool:
    """All zeros is the arm standing straight up. If that reports a collision, the
    self-collision flags are wrong and nothing downstream will work."""
    free = is_valid(robot, [0.0] * robot.dof)
    print(f"  home config collision-free: {free}")
    return free


def check_obstacle_is_detected(robot: Robot) -> bool:
    """Drop a box exactly where the arm is standing. This must report a collision —
    it proves the checker is actually looking at obstacles and not just self-contacts."""
    box = add_box(robot.client, [0.05, 0.05, 0.15], [0.0, 0.0, 0.15])
    set_config(robot, [0.0] * robot.dof)
    hit = in_collision(robot, [box])
    print(f"  box through the arm detected: {hit}")
    p.removeBody(box, physicsClientId=robot.client)
    return hit


def benchmark(robot: Robot, obstacles: list[int], n_checks: int = 3000) -> float:
    """Random configurations inside the joint limits, checked one at a time.

    This mirrors what OMPL does, so the rate transfers directly to planning cost.
    """
    rng = random.Random(0)
    configs = [
        [rng.uniform(low, high) for low, high in zip(robot.lower, robot.upper)]
        for _ in range(n_checks)
    ]

    start = time.perf_counter()
    valid_count = sum(is_valid(robot, config, obstacles) for config in configs)
    elapsed = time.perf_counter() - start

    rate = n_checks / elapsed
    print(f"  {rate:,.0f} checks/sec  ({n_checks} checks in {elapsed:.2f}s)")
    print(f"  {valid_count}/{n_checks} sampled configs were valid "
          f"({100 * valid_count / n_checks:.1f}%)")
    return rate


def main() -> int:
    if not URDF.is_file():
        print(f"ERROR: {URDF} not found. Run scripts/01_prepare_urdf.py first.")
        return 1

    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, URDF)
        describe(robot)

        print("\nsanity checks")
        ok_home = check_home_is_free(robot)
        ok_box = check_obstacle_is_detected(robot)

        # A cluttered scene rather than a single box, because scene size is exactly
        # what varies across the dataset and the timing has to reflect that.
        # Everything sits within the arm's ~280 mm reach.
        print("\nbenchmark (6-obstacle scene)")
        obstacles = [
            add_box(client, [0.08, 0.02, 0.10], [0.15, 0.00, 0.10]),
            add_box(client, [0.02, 0.08, 0.10], [0.00, 0.15, 0.10]),
            add_box(client, [0.10, 0.10, 0.01], [0.10, 0.10, 0.22]),
            add_box(client, [0.03, 0.03, 0.06], [-0.12, 0.08, 0.06]),
            add_box(client, [0.03, 0.03, 0.06], [0.08, -0.14, 0.06]),
        ]
        # Deliberately no ground plane. The arm is bolted to its mounting surface, so
        # the base link is permanently in contact with it — and since any contact means
        # invalid, including the surface makes every configuration invalid. Scene
        # generators must keep obstacles clear of the base for the same reason.
        benchmark(robot, obstacles)

        if not (ok_home and ok_box):
            print("\nFAIL: collision checker is not behaving. Inspect the URDF flags.")
            return 1

        print("\nOK. Note the checks/sec figure.")
        return 0
    finally:
        p.disconnect(client)


if __name__ == "__main__":
    raise SystemExit(main())
