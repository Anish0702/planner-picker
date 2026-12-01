"""Tests for the robot loader and collision checker.

The most important test here is `test_every_link_has_collision_geometry`. PyBullet
skips meshes it cannot parse *without raising*, so a broken mesh set produces a robot
that loads cleanly and then fails to collide on those links. That is a silent wrong
answer, and it already happened once with the upstream 280 Pi meshes.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pybullet as p
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.sim.robot import in_collision, is_valid, load_robot, set_config  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"


@pytest.fixture
def robot():
    """One headless PyBullet client per test, torn down after."""
    if not URDF.is_file():
        pytest.skip("run scripts/01_prepare_urdf.py first")
    client = p.connect(p.DIRECT)
    try:
        yield load_robot(client, URDF)
    finally:
        p.disconnect(client)


def make_box(client, half_extents, position):
    shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=half_extents,
                                   physicsClientId=client)
    return p.createMultiBody(baseCollisionShapeIndex=shape, basePosition=position,
                             physicsClientId=client)


def test_robot_has_six_movable_joints(robot):
    assert robot.dof == 6


def test_joint_limits_match_the_urdf(robot):
    # Straight from mycobot_280_pi.urdf. If these drift, the OMPL state space bounds
    # are wrong and every generated problem is sampled from the wrong space.
    expected = [2.9321, 2.4434, 2.6179, 2.6179, 2.7925, 3.14159]
    for upper, want in zip(robot.upper, expected):
        assert upper == pytest.approx(want, abs=1e-4)


def test_every_link_has_collision_geometry(robot):
    """Guards the silent-mesh-skip failure mode.

    A link with no collision shape never reports contact, so the planner happily
    drives it through obstacles and every label derived from it is wrong.
    """
    link_count = p.getNumJoints(robot.body_id, physicsClientId=robot.client)
    # -1 is the base link, then one entry per joint.
    for link_index in range(-1, link_count):
        shapes = p.getCollisionShapeData(robot.body_id, link_index,
                                         physicsClientId=robot.client)
        assert shapes, f"link {link_index} has no collision geometry"


def test_home_configuration_is_collision_free(robot):
    assert is_valid(robot, [0.0] * robot.dof)


def test_obstacle_intersecting_the_arm_is_detected(robot):
    box = make_box(robot.client, [0.05, 0.05, 0.15], [0.0, 0.0, 0.15])
    set_config(robot, [0.0] * robot.dof)
    assert in_collision(robot, [box])


def test_distant_obstacle_is_not_detected(robot):
    """Well outside the arm's ~280 mm reach, so it must not affect validity."""
    box = make_box(robot.client, [0.05, 0.05, 0.05], [2.0, 2.0, 0.05])
    assert is_valid(robot, [0.0] * robot.dof, [box])


def test_self_collision_is_detected(robot):
    """Fold the arm back on itself hard enough that links must overlap.

    Without URDF_USE_SELF_COLLISION this silently passes, which would let the planner
    return paths the real arm cannot execute.
    """
    folded = [0.0, -2.4, 2.6, 2.6, 0.0, 0.0]
    set_config(robot, folded)
    assert in_collision(robot), "folded configuration should self-collide"


def _box_gap(robot, box) -> float:
    pts = p.getClosestPoints(robot.body_id, box, 0.2, physicsClientId=robot.client)
    return min(pt[8] for pt in pts)


def test_near_miss_is_free_and_real_penetration_is_caught(robot):
    """1.5 mm away counts as free; 3 mm into the arm counts as a collision."""
    home = [0.0] * robot.dof
    set_config(robot, home)
    box = make_box(robot.client, [0.02, 0.02, 0.02], [0.15, 0.0, 0.25])
    gap = _box_gap(robot, box)

    def place(offset):
        p.resetBasePositionAndOrientation(box, [0.15 - gap + offset, 0.0, 0.25], [0, 0, 0, 1],
                                          physicsClientId=robot.client)

    place(0.0015)
    assert _box_gap(robot, box) == pytest.approx(0.0015, abs=2e-4)
    assert is_valid(robot, home)
    place(-0.003)
    assert not is_valid(robot, home)


def test_verdict_does_not_depend_on_what_was_checked_before(robot):
    """The ML-6 night-1 crash, replayed (tests/data/history_repro.json).

    PyBullet keeps reporting a pair it touched recently at small positive distances.
    With the old any-contact rule this start became "in collision" right after one
    KPIECE1 run, although nothing about the start had changed. The verdict must
    depend on the configuration only.
    """
    import json

    from src.planning.ompl_runner import quiet_ompl, solve
    from src.sim.scene import Scene, add_floor, build_scene

    quiet_ompl()
    fx = json.loads((REPO_ROOT / "tests" / "data" / "history_repro.json").read_text())
    add_floor(robot.client, robot)
    build_scene(robot.client, Scene.from_dict(fx["scene"]))
    assert is_valid(robot, fx["start_q"])
    solve(robot, fx["start_q"], fx["goal_q"], "KPIECE1", 5.0, 0.002, seed=fx["kpiece_seed"])
    assert is_valid(robot, fx["start_q"])


def _rpy_matrix(r, p_, y):
    import math

    import numpy as np
    cr, sr, cp, sp, cy, sy = (math.cos(r), math.sin(r), math.cos(p_), math.sin(p_),
                              math.cos(y), math.sin(y))
    return (np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
            @ np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
            @ np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]]))


def _placed_box(obj_path, xyz, rpy):
    """Axis-aligned box (min, max) of a mesh's vertices placed in its link frame."""
    import numpy as np
    v = np.array([[float(x) for x in line.split()[1:4]]
                  for line in open(obj_path) if line.startswith("v ")])
    placed = v @ _rpy_matrix(*rpy).T + np.array(xyz)
    return placed.min(axis=0), placed.max(axis=0)


def test_collision_hulls_sit_where_the_real_links_are():
    """Each hull must cover the same region of its link as the real (visual) mesh.

    A hull has the same bounding box as the mesh it was made from, so in the link
    frame the two boxes must agree. Catches the bug found 20 Oct 2026: Pi URDF mesh
    origins applied to M5 meshes put the joint5 hull ~39 mm beside the real wrist.
    """
    import json
    import xml.etree.ElementTree as ET

    manifest_path = REPO_ROOT / "robot" / "visual" / "manifest.json"
    if not manifest_path.is_file():
        pytest.skip("run scripts/15_build_visual_model.py first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))["meshes"]
    links = {link.get("name"): link for link in ET.parse(URDF).getroot().findall("link")}
    for name, info in manifest.items():
        if info.get("link") is None:        # the gripper: drawn only, no planning hull
            continue
        collision = links[info["link"]].find("collision")
        origin = collision.find("origin")
        hull_file = REPO_ROOT / "robot" / collision.find("geometry/mesh").get("filename")
        hull = _placed_box(hull_file, [float(x) for x in origin.get("xyz").split()],
                           [float(x) for x in origin.get("rpy").split()])
        real = _placed_box(REPO_ROOT / "robot" / "visual" / f"{name}.obj",
                           info["origin_xyz"], info["origin_rpy"])
        for hull_edge, real_edge in zip(hull, real):
            assert abs(hull_edge - real_edge).max() < 0.003, f"{name} hull is off its link"
