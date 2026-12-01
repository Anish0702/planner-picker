"""Day 1 environment check.

Answers four questions, in order of how badly they block everything else:

  1. Do ompl and pybullet import at all?
  2. Does OMPL actually *solve* something, or does it just import?
  3. Does PyBullet start headless?
  4. How many collision checks per second does this machine do?

Question 4 is the important one. A sampling-based planner spends nearly all of its
time asking "is this configuration in collision?", so that rate sets how long the
whole dataset takes to generate. Measure it before deciding how many problems to run.

Run:  python scripts/00_check_env.py
"""

from __future__ import annotations

import platform
import random
import sys
import time

# Each check appends (name, ok, detail) so main() can print one summary at the end
# instead of scattering pass/fail lines through the output.
Result = tuple[str, bool, str]


def check_python() -> Result:
    """OMPL wheels have the widest coverage on 3.10, so warn on anything older."""
    v = sys.version_info
    text = f"{v.major}.{v.minor}.{v.micro} on {platform.system()}"
    return ("python >= 3.10", v >= (3, 10), text)


def check_imports() -> list[Result]:
    """Import each package separately so one failure doesn't hide the others."""
    results: list[Result] = []

    for name, import_path in [
        ("numpy", "numpy"),
        ("pandas", "pandas"),
        ("pyarrow", "pyarrow"),
        ("sklearn", "sklearn"),
        ("pybullet", "pybullet"),
    ]:
        try:
            mod = __import__(import_path)
            version = getattr(mod, "__version__", "unknown")
            results.append((f"import {name}", True, version))
        except Exception as exc:
            results.append((f"import {name}", False, str(exc)))

    # ompl is a namespace package and carries no __version__ attribute,
    # so the version comes from the installed distribution metadata instead.
    try:
        import importlib.metadata as metadata

        from ompl import base, geometric  # noqa: F401

        results.append(("import ompl", True, metadata.version("ompl")))
    except Exception as exc:
        results.append(("import ompl", False, str(exc)))

    return results


def check_ompl_solve() -> Result:
    """Solve a toy 2D problem end to end.

    Importing ompl only proves the bindings loaded. This proves the planner,
    the state space and the validity-checker callback all talk to each other,
    which is where broken builds usually fall over.

    The problem: go corner to corner in a unit square with a disc in the middle.
    """
    try:
        from ompl import base as ob
        from ompl import geometric as og
    except Exception as exc:
        return ("ompl solves a toy problem", False, f"import failed: {exc}")

    try:
        space = ob.RealVectorStateSpace(2)
        bounds = ob.RealVectorBounds(2)
        bounds.setLow(0.0)
        bounds.setHigh(1.0)
        space.setBounds(bounds)

        def is_valid(state) -> bool:
            # Invalid inside a disc of radius 0.2 centred on the square.
            dx = state[0] - 0.5
            dy = state[1] - 0.5
            return (dx * dx + dy * dy) > 0.04

        setup = og.SimpleSetup(space)
        # This wheel's bindings take a plain Python callable. The Boost-era
        # ob.StateValidityCheckerFn(...) wrapper that every tutorial uses does
        # not exist here — see the OMPL API notes in docs/DEV_NOTES.md.
        setup.setStateValidityChecker(is_valid)

        si = setup.getSpaceInformation()
        si.setStateValidityCheckingResolution(0.01)

        # States come from space.allocState(); there is no ob.State(space)
        # constructor and no ScopedState in these bindings.
        start = space.allocState()
        start[0], start[1] = 0.05, 0.05
        goal = space.allocState()
        goal[0], goal[1] = 0.95, 0.95
        setup.setStartAndGoalStates(start, goal)

        # Cost threshold of infinity makes the optimizing planners stop at their
        # first solution instead of using the whole timeout. The real pipeline
        # depends on this, so it is worth proving it works on day one.
        objective = ob.PathLengthOptimizationObjective(si)
        objective.setCostThreshold(ob.Cost(float("inf")))
        setup.setOptimizationObjective(objective)

        setup.setPlanner(og.RRTConnect(si))
        setup.solve(1.0)

        # Approximate solutions count as failures here, same as in the real pipeline.
        if not setup.haveExactSolutionPath():
            return ("ompl solves a toy problem", False, "no exact solution found")

        elapsed = setup.getLastPlanComputationTime()
        return ("ompl solves a toy problem", True, f"exact solution in {elapsed * 1000:.1f} ms")
    except Exception as exc:
        return ("ompl solves a toy problem", False, str(exc))


def check_planners_available() -> Result:
    """Confirm all five planners the project needs exist in this build.

    OMPL builds can ship with different planner sets, and finding out in week 4
    that BIT* is missing would invalidate everything generated up to then.
    """
    wanted = ["RRTConnect", "RRTstar", "BITstar", "PRM", "KPIECE1"]
    try:
        from ompl import geometric as og

        missing = [name for name in wanted if not hasattr(og, name)]
        if missing:
            return ("all 5 planners present", False, f"missing: {', '.join(missing)}")
        return ("all 5 planners present", True, ", ".join(wanted))
    except Exception as exc:
        return ("all 5 planners present", False, str(exc))


def check_pybullet_headless() -> Result:
    """Start PyBullet with no window. Data generation never needs a GUI."""
    try:
        import pybullet as p

        client = p.connect(p.DIRECT)
        if client < 0:
            return ("pybullet starts headless", False, "connect(DIRECT) returned < 0")
        p.disconnect(client)
        return ("pybullet starts headless", True, "DIRECT client ok")
    except Exception as exc:
        return ("pybullet starts headless", False, str(exc))


def benchmark_collision_checks(n_checks: int = 2000) -> Result:
    """Measure collision checks per second.

    Uses the KUKA arm that ships with pybullet_data as a stand-in, because the
    myCobot URDF isn't in the repo yet. The number will shift once we swap in the
    real robot and real scenes, but the order of magnitude is what we need today:
    it tells us whether generating thousands of problems takes hours or weeks.

    One "check" is exactly what the planner does per state: set the joints, run
    collision detection, read contacts.
    """
    try:
        import pybullet as p
        import pybullet_data

        client = p.connect(p.DIRECT)
        p.setAdditionalSearchPath(pybullet_data.getDataPath(), physicsClientId=client)

        robot = p.loadURDF("kuka_iiwa/model.urdf", useFixedBase=True, physicsClientId=client)
        p.loadURDF("plane.urdf", physicsClientId=client)

        joints = [
            i
            for i in range(p.getNumJoints(robot, physicsClientId=client))
            if p.getJointInfo(robot, i, physicsClientId=client)[2] != p.JOINT_FIXED
        ]

        rng = random.Random(0)
        configs = [[rng.uniform(-2.0, 2.0) for _ in joints] for _ in range(n_checks)]

        start = time.perf_counter()
        for config in configs:
            for joint, value in zip(joints, config):
                p.resetJointState(robot, joint, value, physicsClientId=client)
            p.performCollisionDetection(physicsClientId=client)
            p.getContactPoints(bodyA=robot, physicsClientId=client)
        elapsed = time.perf_counter() - start

        p.disconnect(client)

        rate = n_checks / elapsed
        # Below ~5k/s the full dataset stops being an overnight job, so flag it.
        ok = rate > 5000
        detail = f"{rate:,.0f} checks/sec ({n_checks} checks in {elapsed:.2f}s)"
        if not ok:
            detail += "  <-- slow; cut the problem count"
        return ("collision check rate", ok, detail)
    except Exception as exc:
        return ("collision check rate", False, str(exc))


def main() -> int:
    print("Planner-Picker environment check")
    print("=" * 62)

    results: list[Result] = [check_python()]
    results.extend(check_imports())

    # Only worth running the heavier checks if the imports worked.
    imports_ok = all(ok for name, ok, _ in results if name.startswith("import"))
    if imports_ok:
        results.append(check_ompl_solve())
        results.append(check_planners_available())
        results.append(check_pybullet_headless())
        results.append(benchmark_collision_checks())
    else:
        print("\n  (skipping solve and benchmark checks — fix the imports first)\n")

    print()
    for name, ok, detail in results:
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}]  {name:<28}  {detail}")

    failed = [name for name, ok, _ in results if not ok]
    print("=" * 62)

    if failed:
        print(f"{len(failed)} check(s) failed: {', '.join(failed)}")
        print("See docs/SETUP-WSL2.md.")
        return 1

    print("All checks passed. Note the collision check rate —")
    print("it decides how many problems the dataset can afford.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
