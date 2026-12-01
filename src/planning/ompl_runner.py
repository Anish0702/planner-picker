"""One OMPL solve on the myCobot, with everything the dataset needs to log about it.

Each call builds a fresh SimpleSetup and planner. That is stricter than calling
`ss.clear()` between runs: nothing, not even PRM's roadmap, can carry over from one
run to the next and make later repeats look faster than they are.

API notes for the ompl 2.0.1 nanobind wheel are in docs/DEV_NOTES.md ("OMPL Python API").
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ompl import base as ob
from ompl import geometric as og
from ompl import util as ou

from src.quiet import mute_exit_leak_reports
from src.sim.robot import Robot, is_valid

# Anything that imports OMPL through here gets a clean exit (see src/quiet.py).
mute_exit_leak_reports()

PLANNERS = {
    "RRTConnect": og.RRTConnect,
    "RRTstar": og.RRTstar,
    "BITstar": og.BITstar,
    "PRM": og.PRM,
    "KPIECE1": og.KPIECE1,
}

# Fraction of the state space's maximum extent (about 13.5 rad for this arm) between
# two collision checks along an edge. Frozen at 0.002 (~0.027 rad, ~8 mm at full reach)
# in configs/generation_v1.json: 0.005 is a ~19 mm step, which can jump through a
# 2 cm shelf. The batch runner reads the config; this default only serves scripts.
DEFAULT_VALIDITY_RESOLUTION = 0.002


@dataclass
class SolveResult:
    planner: str
    solved_exact: bool
    approximate: bool        # OMPL found only an approximate path. Counts as a failure.
    time_s: float            # getLastPlanComputationTime(); about timeout_s if unsolved
    path_length: float | None
    path: list[list[float]] = field(repr=False)   # raw, unsimplified; empty if unsolved
    n_validity_checks: int   # how many times OMPL asked "is this config valid?"
    timeout_s: float
    validity_resolution: float


def quiet_ompl() -> None:
    """OMPL logs Info/Debug lines for every solve, which floods a batch run."""
    ou.setLogLevel(ou.LOG_WARN)


def seed_ompl(seed: int) -> None:
    """Reseed OMPL's global RNG. Called right before every solve.

    OMPL prints "Changing seed now will not lead to deterministic sampling" when this is
    called after the first planner exists. Tested 2026-10-13 on the 2.0.1 wheel, that
    warning is wrong for our use: each solve builds a fresh planner, which draws its RNG
    seeds from the global generator, so the same seed reproduces the same run (same
    checks, same path) for RRTConnect, RRT*, BIT* and KPIECE1, in any order and in a
    fresh process. PRM is the exception: it is not reproducible from the seed.
    The log level is dropped only around this call so the misleading line does not
    flood the batch logs, while real errors elsewhere still print.
    """
    if seed == 0:
        seed = 1   # OMPL rejects 0 and silently substitutes 1; do it explicitly
    previous = ou.getLogLevel()
    ou.setLogLevel(ou.LOG_NONE)
    ou.RNG.setSeed(seed)
    ou.setLogLevel(previous)


def make_state_space(robot: Robot) -> ob.RealVectorStateSpace:
    """Joint limits from the URDF become the bounds of a 6-D real vector space."""
    space = ob.RealVectorStateSpace(robot.dof)
    bounds = ob.RealVectorBounds(robot.dof)
    for i, (low, high) in enumerate(zip(robot.lower, robot.upper)):
        bounds.setLow(i, low)
        bounds.setHigh(i, high)
    space.setBounds(bounds)
    return space


def solve(
    robot: Robot,
    start_q,
    goal_q,
    planner_name: str,
    timeout_s: float,
    validity_resolution: float = DEFAULT_VALIDITY_RESOLUTION,
    seed: int | None = None,
) -> SolveResult:
    """Plan from start_q to goal_q with one planner and return what happened.

    Start and goal must already be valid. An invalid endpoint would make the run a
    guaranteed failure that tells us nothing about the planner, so it is an error here.

    `seed` reseeds OMPL just before planning. The batch runner passes the same seed to
    every planner on a given (problem, repeat): common random numbers, so differences
    between planners are not just differences in luck.
    """
    if not is_valid(robot, start_q):
        raise ValueError("start configuration is in collision")
    if not is_valid(robot, goal_q):
        raise ValueError("goal configuration is in collision")

    dof = robot.dof
    space = make_state_space(robot)
    setup = og.SimpleSetup(space)

    # A list, not an int, so the nested function can update it in place.
    checks = [0]

    def check_state(state) -> bool:
        checks[0] += 1
        return is_valid(robot, [state[i] for i in range(dof)])

    setup.setStateValidityChecker(check_state)
    si = setup.getSpaceInformation()
    si.setStateValidityCheckingResolution(validity_resolution)

    start = space.allocState()
    goal = space.allocState()
    for i in range(dof):
        start[i] = float(start_q[i])
        goal[i] = float(goal_q[i])
    setup.setStartAndGoalStates(start, goal)

    # Infinite cost threshold: RRT*, BIT* and PRM stop at the first solution instead
    # of spending the whole timeout improving it. Set for every planner so all five
    # run under the same objective.
    objective = ob.PathLengthOptimizationObjective(si)
    objective.setCostThreshold(ob.Cost(float("inf")))
    setup.setOptimizationObjective(objective)

    # Seed after everything else is built and immediately before the planner is
    # created, so nothing else can consume random numbers in between.
    if seed is not None:
        seed_ompl(seed)
    setup.setPlanner(PLANNERS[planner_name](si))
    setup.solve(timeout_s)

    exact = setup.haveExactSolutionPath()
    approximate = setup.haveSolutionPath() and not exact

    path: list[list[float]] = []
    path_length = None
    if exact:
        # No simplification here: it would be inside the timed result's meaning,
        # and the raw path is what later DL/RL work wants.
        solution = setup.getSolutionPath()
        path_length = solution.length()
        for k in range(solution.getStateCount()):
            state = solution.getState(k)
            path.append([state[i] for i in range(dof)])

    return SolveResult(
        planner=planner_name,
        solved_exact=exact,
        approximate=approximate,
        time_s=setup.getLastPlanComputationTime(),
        path_length=path_length,
        path=path,
        n_validity_checks=checks[0],
        timeout_s=timeout_s,
        validity_resolution=validity_resolution,
    )
