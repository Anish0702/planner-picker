"""First OMPL solves on the real robot: how many collision checks does a solve cost?

Checks/sec alone does not size the dataset. Checks per solve does, and that is only
known once a real planner runs on the real arm. This script runs RRTConnect on a
handful of random problems in the 5-box benchmark scene from 02_load_robot.py and
reports time and checks per solve.

It also runs the same problems at more than one validity checking resolution,
because the resolution has to be frozen before any data is generated.

Kept as the record behind the week-1 numbers, so it deliberately has no
floor (add_floor came later). Use 04/05/06 for anything that becomes data.

Run:  python scripts/03_first_solve.py [--problems 10] [--resolutions 0.005 0.002]
"""

from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

import numpy as np
import pybullet as p

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.planning.ompl_runner import (  # noqa: E402
    PLANNERS, make_state_space, quiet_ompl, seed_ompl, solve,
)
from src.sim.robot import Robot, is_valid, load_robot  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"
TIMEOUT_S = 5.0


def add_box(client: int, half_extents, position) -> int:
    shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=half_extents,
                                   physicsClientId=client)
    return p.createMultiBody(baseCollisionShapeIndex=shape, basePosition=position,
                             physicsClientId=client)


def build_benchmark_scene(client: int) -> list[int]:
    """Same five boxes as 02_load_robot.py, so the two scripts' numbers line up."""
    return [
        add_box(client, [0.08, 0.02, 0.10], [0.15, 0.00, 0.10]),
        add_box(client, [0.02, 0.08, 0.10], [0.00, 0.15, 0.10]),
        add_box(client, [0.10, 0.10, 0.01], [0.10, 0.10, 0.22]),
        add_box(client, [0.03, 0.03, 0.06], [-0.12, 0.08, 0.06]),
        add_box(client, [0.03, 0.03, 0.06], [0.08, -0.14, 0.06]),
    ]


def sample_valid_config(robot: Robot, rng: np.random.Generator) -> list[float]:
    """Uniform inside the joint limits, rejected until collision-free."""
    while True:
        q = rng.uniform(robot.lower, robot.upper).tolist()
        if is_valid(robot, q):
            return q


def straight_line_is_free(robot: Robot, a, b, n: int = 20) -> bool:
    """Same 20-point check as the line_collision_fraction feature. A free line means
    the problem is close to trivial, which is worth knowing when reading the times."""
    a, b = np.asarray(a), np.asarray(b)
    return all(is_valid(robot, (a + t * (b - a)).tolist()) for t in np.linspace(0, 1, n))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--problems", type=int, default=10)
    parser.add_argument("--resolutions", type=float, nargs="+", default=[0.005, 0.002])
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--all-planners", action="store_true",
                        help="also run the other four planners once on problem 0")
    args = parser.parse_args()

    if not URDF.is_file():
        print(f"ERROR: {URDF} not found. Run scripts/01_prepare_urdf.py first.")
        return 1

    quiet_ompl()
    seed_ompl(args.seed)

    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, URDF)
        build_benchmark_scene(client)

        extent = make_state_space(robot).getMaximumExtent()
        print(f"state space max extent: {extent:.2f} rad")

        rng = np.random.default_rng(args.seed)
        problems = [(sample_valid_config(robot, rng), sample_valid_config(robot, rng))
                    for _ in range(args.problems)]
        line_free = [straight_line_is_free(robot, s, g) for s, g in problems]
        print(f"{args.problems} problems, {sum(line_free)} with a collision-free straight line\n")

        for resolution in args.resolutions:
            step = resolution * extent
            print(f"--- RRTConnect, resolution {resolution} "
                  f"(step {step:.3f} rad, about {step * 280:.0f} mm at 280 mm reach)")
            print(f"  {'#':>2} {'exact':>5} {'time_ms':>9} {'checks':>8} "
                  f"{'checks/s':>9} {'length':>7} {'wpts':>4} line_free")
            results = []
            for k, (start, goal) in enumerate(problems):
                r = solve(robot, start, goal, "RRTConnect", TIMEOUT_S, resolution)
                results.append(r)
                rate = r.n_validity_checks / r.time_s if r.time_s > 0 else float("nan")
                length = f"{r.path_length:.2f}" if r.path_length is not None else "-"
                print(f"  {k:>2} {str(r.solved_exact):>5} {r.time_s * 1000:>9.1f} "
                      f"{r.n_validity_checks:>8} {rate:>9,.0f} {length:>7} "
                      f"{len(r.path):>4} {line_free[k]}")

            solved = [r for r in results if r.solved_exact]
            print(f"  solved {len(solved)}/{len(results)}")
            if solved:
                print(f"  median time  {statistics.median(r.time_s for r in solved) * 1000:.1f} ms"
                      f"   median checks/solve {statistics.median(r.n_validity_checks for r in solved):,.0f}"
                      f"   (solved runs only)")
            print()

        if args.all_planners:
            start, goal = problems[0]
            print(f"--- all planners, problem 0, resolution {args.resolutions[0]}")
            for name in PLANNERS:
                r = solve(robot, start, goal, name, TIMEOUT_S, args.resolutions[0])
                length = f"{r.path_length:.2f}" if r.path_length is not None else "-"
                print(f"  {name:<10} exact={r.solved_exact!s:<5} approx={r.approximate!s:<5} "
                      f"{r.time_s * 1000:8.1f} ms  checks={r.n_validity_checks:<7} length={length}")
        return 0
    finally:
        p.disconnect(client)


if __name__ == "__main__":
    raise SystemExit(main())
