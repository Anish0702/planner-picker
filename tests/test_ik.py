"""Tests for IK goal generation (src/data/ik.py, ik_pose_problems).

The key property: an accepted goal really puts the flange within MAX_RESIDUAL_M of
its target, measured by forward kinematics and not by trusting the IK solver, and
that target sits just outside a box face.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pybullet as p
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.data.ik import (  # noqa: E402
    MAX_RESIDUAL_M, STANDOFF_M, NoIKGoal, flange_position, sample_face_target, sample_ik_goal,
    solve_ik,
)
from src.data.problems import ik_pose_problems  # noqa: E402
from src.sim.generators import generate_scene, scene_seed, yaw_quaternion  # noqa: E402
from src.sim.robot import is_valid, load_robot  # noqa: E402
from src.sim.scene import Box, add_floor, build_scene  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"


@pytest.fixture
def world():
    """Robot + floor in a fresh headless client."""
    if not URDF.is_file():
        pytest.skip("run scripts/01_prepare_urdf.py first")
    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, URDF)
        _, floor_top = add_floor(client, robot)
        yield robot, floor_top
    finally:
        p.disconnect(client)


def distance_outside_box(point, box: Box) -> float:
    """How far a point sits outside the box surface (in the box frame; <= 0 means inside)."""
    rotation = np.array(p.getMatrixFromQuaternion(box.orientation)).reshape(3, 3)
    local = rotation.T @ (np.asarray(point) - np.array(box.position))
    excess = np.abs(local) - np.array(box.size) / 2
    return float(np.linalg.norm(np.maximum(excess, 0.0))) if excess.max() > 0 else float(excess.max())


@pytest.mark.parametrize("yaw", [0.0, 0.7])
def test_face_target_is_just_outside_the_box_and_never_below_it(yaw):
    box = Box(position=[0.2, 0.0, 0.05], size=[0.1, 0.06, 0.04], orientation=yaw_quaternion(yaw))
    rng = np.random.default_rng(0)
    for _ in range(200):
        face = sample_face_target(box, rng)
        gap = distance_outside_box(face["target"], box)
        assert STANDOFF_M[0] - 1e-9 <= gap <= STANDOFF_M[1] + 1e-9
        assert gap == pytest.approx(face["standoff_m"])
        assert face["target"][2] >= box.position[2] - box.size[2] / 2   # never under the box


def test_ik_reaches_points_the_arm_can_reach(world):
    """IK is local, so not every attempt succeeds; but with restarts nearly all should.

    Targets come from FK of random configs, so each one is reachable by construction.
    In an empty world every reached config is also collision-free unless it self-collides.
    """
    robot, _ = world
    rng = np.random.default_rng(1)
    reached = 0
    for _ in range(30):
        target = flange_position(robot, rng.uniform(robot.lower, robot.upper))
        q, residual, outcome = solve_ik(robot, target, rng)
        assert np.all(np.array(q) >= robot.lower) and np.all(np.array(q) <= robot.upper)
        assert residual == pytest.approx(np.linalg.norm(flange_position(robot, q) - target))
        reached += outcome != "residual"
    assert reached >= 27


def test_accepted_goal_is_valid_in_reach_and_next_to_its_box(world):
    robot, floor_top = world
    scene = generate_scene("shelf", 0, scene_seed("shelf", 0, 0), floor_top)
    build_scene(robot.client, scene)
    rng = np.random.default_rng(2)
    for _ in range(5):
        q, residual, _, record = sample_ik_goal(robot, scene.objects, rng, floor_top)
        assert residual <= MAX_RESIDUAL_M
        assert is_valid(robot, q)
        box = scene.objects[record["box_index"]]
        gap = distance_outside_box(flange_position(robot, q), box)
        assert gap <= STANDOFF_M[1] + MAX_RESIDUAL_M


def test_scene_with_nothing_in_reach_raises_no_ik_goal(world):
    robot, floor_top = world
    far_box = Box(position=[1.0, 0.0, 0.05], size=[0.1, 0.1, 0.1])
    with pytest.raises(NoIKGoal):
        sample_ik_goal(robot, [far_box], np.random.default_rng(3), floor_top, max_tries=20)


def test_ik_pose_problems_are_deterministic_and_record_targets(world):
    robot, floor_top = world
    scene = generate_scene("table", 1, scene_seed("table", 1, 0), floor_top)
    build_scene(robot.client, scene)
    first, targets = ik_pose_problems(robot, scene, 3, floor_top)
    second, _ = ik_pose_problems(robot, scene, 3, floor_top)
    assert first == second
    assert set(targets) == {pr["problem_id"] for pr in first}
    assert all(pr["generation_mode"] == "ik_pose" and pr["ik_residual_m"] <= MAX_RESIDUAL_M
               for pr in first)


def test_targets_come_only_from_the_family_layout_and_pairs_get_ik_starts(world):
    from src.sim.generators import Difficulty, base_object_count
    robot, floor_top = world
    hard = Difficulty(name="hard", overhangs=1, overhang_height=(0.26, 0.36), extra_boxes=4)
    seed = scene_seed("bin", 2, 0)
    scene = generate_scene("bin", 2, seed, floor_top, hard)
    build_scene(robot.client, scene)
    n_base = base_object_count("bin", seed, floor_top)
    problems, targets = ik_pose_problems(robot, scene, 4, floor_top,
                                         n_target_objects=n_base, pair_every=2)
    assert [pr["generation_mode"] for pr in problems] == ["ik_pose", "ik_pair"] * 2
    for pr in problems:
        record = targets[pr["problem_id"]]
        assert record["box_index"] < n_base
        assert is_valid(robot, pr["start_q"])
        if pr["generation_mode"] == "ik_pair":
            assert record["start_target"]["box_index"] < n_base
        else:
            assert record["start_target"] is None
