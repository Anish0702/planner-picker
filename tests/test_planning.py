"""Tests for the OMPL solve wrapper on the real robot.

These guard the things that would quietly corrupt labels: a "solved" run whose path
does not actually start and end where it should, waypoints in collision, and
invalid endpoints being planned for instead of rejected.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pybullet as p
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.planning.ompl_runner import PLANNERS, quiet_ompl, solve  # noqa: E402
from src.sim.robot import is_valid, load_robot  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"

# Two collision-free configurations with no obstacles in the world.
START = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
GOAL = [1.0, 0.5, -0.5, 0.3, 0.2, -0.4]


@pytest.fixture
def robot():
    if not URDF.is_file():
        pytest.skip("run scripts/01_prepare_urdf.py first")
    quiet_ompl()
    client = p.connect(p.DIRECT)
    try:
        yield load_robot(client, URDF)
    finally:
        p.disconnect(client)


def test_all_five_planners_are_registered():
    assert set(PLANNERS) == {"RRTConnect", "RRTstar", "BITstar", "PRM", "KPIECE1"}


@pytest.mark.parametrize("planner", list(PLANNERS))
def test_free_space_solve_is_exact_and_well_formed(robot, planner):
    result = solve(robot, START, GOAL, planner, timeout_s=2.0)

    assert result.solved_exact
    assert not result.approximate
    assert result.path_length is not None and result.path_length > 0
    assert result.n_validity_checks > 0
    # The path must start and end exactly at the requested configurations.
    assert result.path[0] == pytest.approx(START, abs=1e-9)
    assert result.path[-1] == pytest.approx(GOAL, abs=1e-9)
    assert all(is_valid(robot, q) for q in result.path)


@pytest.mark.parametrize("planner", ["RRTConnect", "RRTstar", "BITstar", "KPIECE1"])
def test_same_seed_reproduces_the_same_run(robot, planner):
    """Common random numbers depend on this. PRM is excluded: it is not reproducible
    from the seed (see seed_ompl)."""
    a = solve(robot, START, GOAL, planner, timeout_s=2.0, seed=12345)
    b = solve(robot, START, GOAL, planner, timeout_s=2.0, seed=12345)
    assert a.n_validity_checks == b.n_validity_checks
    assert a.path == b.path


def test_invalid_start_is_rejected(robot):
    folded = [0.0, -2.4, 2.6, 2.6, 0.0, 0.0]   # self-collides, see test_robot.py
    with pytest.raises(ValueError, match="start"):
        solve(robot, folded, GOAL, "RRTConnect", timeout_s=1.0)
