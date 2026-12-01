"""Tests for the gripper planning model and the held object (ML v2 design, sections 1 and 4).

Two silent failure modes are guarded here:
  - a gripper link without collision geometry (PyBullet skips bad meshes quietly);
  - a held object that never collides. PyBullet reports no contacts between two
    static (mass 0) bodies, so a static held box would pass through every scene box
    and the floor while the checker says "free".
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pybullet as p
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.sim.robot import (GRIPPER_SELF_COLLISION_FILTERS, HELD_IGNORED_LINKS,  # noqa: E402
                           attach_held,
                           centred_grasp, detach_held, in_collision, is_valid, load_robot,
                           set_config, tcp_pose)
from src.sim.scene import add_floor  # noqa: E402

ARM_URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"
URDF = REPO_ROOT / "robot" / "mycobot_280_pi_gripper.urdf"
GRIPPER_JSON = REPO_ROOT / "robot" / "meshes_gripper" / "gripper.json"
GRIPPER_LINKS = ["gripper_base", "gripper_left", "gripper_right"]
TALL_BLOCK = (0.025, 0.025, 0.050)
CUBE = (0.025, 0.025, 0.025)
N_SELF_SAMPLES = 2000


@pytest.fixture
def robot():
    if not URDF.is_file():
        pytest.skip("run scripts/01_prepare_urdf.py --gripper first")
    client = p.connect(p.DIRECT)
    try:
        yield load_robot(client, URDF)
    finally:
        p.disconnect(client)


def make_box(client, half_extents, position, orientation=(0, 0, 0, 1)):
    shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=half_extents,
                                   physicsClientId=client)
    return p.createMultiBody(baseCollisionShapeIndex=shape, basePosition=position,
                             baseOrientation=orientation, physicsClientId=client)


def random_configs(robot, n, seed=0):
    rng = np.random.default_rng(seed)
    return rng.uniform(robot.lower, robot.upper, size=(n, robot.dof)).tolist()


def tcp_point_world(robot, local):
    """A point given in the tcp frame, in world coordinates."""
    position, orientation = tcp_pose(robot)
    return p.multiplyTransforms(position, orientation, local, (0, 0, 0, 1))[0]


# --- the model itself ---------------------------------------------------------------

def test_arm_part_is_unchanged(robot):
    """Same 6 joints, same names, same order, same limits as the arm-only URDF."""
    client = p.connect(p.DIRECT)
    try:
        arm = load_robot(client, ARM_URDF)
        assert robot.dof == 6
        assert robot.joint_indices == arm.joint_indices
        assert robot.joint_names == arm.joint_names
        assert robot.lower == arm.lower and robot.upper == arm.upper
    finally:
        p.disconnect(client)


def test_every_gripper_link_has_collision_geometry(robot):
    for name in GRIPPER_LINKS:
        index = robot.links[name]
        shapes = p.getCollisionShapeData(robot.body_id, index, physicsClientId=robot.client)
        assert shapes, f"{name} has no collision geometry"
        low, high = p.getAABB(robot.body_id, index, physicsClientId=robot.client)
        extent = max(h - l for l, h in zip(low, high))
        assert 0.005 < extent < 0.4, f"{name} AABB {extent:.3f} m is implausible"
    # and the arm links still have theirs
    for index in range(-1, p.getNumJoints(robot.body_id, physicsClientId=robot.client)):
        if index == robot.links["tcp"]:
            continue                                # a frame only, no geometry by design
        assert p.getCollisionShapeData(robot.body_id, index, physicsClientId=robot.client)


def test_home_configuration_is_still_free(robot):
    assert is_valid(robot, [0.0] * robot.dof)


def _self_contact_pairs(robot):
    p.performCollisionDetection(physicsClientId=robot.client)
    pairs = set()
    for c in p.getContactPoints(bodyA=robot.body_id, bodyB=robot.body_id,
                                physicsClientId=robot.client):
        if c[8] < 0.0:
            pairs.add(tuple(sorted((c[3], c[4]))))
    return pairs


def test_no_gripper_pair_is_in_contact_in_every_config(robot):
    """A pair touching at 100% of configs would make every state invalid; such pairs
    belong in GRIPPER_SELF_COLLISION_FILTERS. Here: none may be left."""
    gripper = {robot.links[n] for n in GRIPPER_LINKS}
    counts: dict[tuple, int] = {}
    for config in random_configs(robot, N_SELF_SAMPLES):
        set_config(robot, config)
        for pair in _self_contact_pairs(robot):
            counts[pair] = counts.get(pair, 0) + 1
    always = [pair for pair, n in counts.items()
              if n == N_SELF_SAMPLES and gripper & set(pair)]
    assert not always, f"gripper pairs in contact in every config: {always}"


def test_each_filtered_pair_really_touches_everywhere(robot):
    """The filter list must not hide pairs that can actually be apart: switch each
    filter off and the pair must be in contact at every sampled config."""
    for name_a, name_b in GRIPPER_SELF_COLLISION_FILTERS:
        a, b = robot.links[name_a], robot.links[name_b]
        p.setCollisionFilterPair(robot.body_id, robot.body_id, a, b, 1,
                                 physicsClientId=robot.client)
        for config in random_configs(robot, 50, seed=1):
            set_config(robot, config)
            assert tuple(sorted((a, b))) in _self_contact_pairs(robot), (name_a, name_b)
        p.setCollisionFilterPair(robot.body_id, robot.body_id, a, b, 0,
                                 physicsClientId=robot.client)


def test_tcp_link_sits_at_the_measured_tcp(robot):
    """tcp in the flange frame = the number 01_prepare_urdf measured from the meshes,
    and agrees with the render model's TCP (scripts/15, fingers at 0): same x/y, and
    5-12 mm further out, because the parallel fingers move forward as they close."""
    info = json.loads(GRIPPER_JSON.read_text())
    for config in ([0.0] * 6, [0.3, -0.5, 0.8, -0.2, 1.0, 2.0]):
        set_config(robot, config)
        flange = p.getLinkState(robot.body_id, robot.links["joint6_flange"],
                                computeForwardKinematics=True, physicsClientId=robot.client)
        inv_pos, inv_orn = p.invertTransform(flange[4], flange[5])
        tcp_world = tcp_pose(robot)[0]
        local = p.multiplyTransforms(inv_pos, inv_orn, tcp_world, (0, 0, 0, 1))[0]
        assert np.allclose(local, info["tcp_in_flange"], atol=1e-5)

    manifest = REPO_ROOT / "robot" / "visual" / "manifest.json"
    if manifest.is_file():
        render_tcp = json.loads(manifest.read_text())["gripper"]["tcp_in_flange"]
        assert abs(local[0] - render_tcp[0]) < 5e-4
        assert abs(local[1] - render_tcp[1]) < 5e-4
        assert 0.005 < local[2] - render_tcp[2] < 0.012


def test_holding_opening_is_25_mm():
    info = json.loads(GRIPPER_JSON.read_text())
    assert info["pad_gap_m_hold"] == pytest.approx(0.025, abs=1e-4)
    assert info["closing_direction"] == "negative"


# --- the held object ----------------------------------------------------------------

def test_held_box_follows_the_tcp(robot):
    grasp = centred_grasp(TALL_BLOCK)
    held = attach_held(robot, TALL_BLOCK, *grasp)
    for config in random_configs(robot, 20, seed=2):
        set_config(robot, config)
        state = p.getLinkState(robot.body_id, robot.links["tcp"], computeForwardKinematics=True,
                               physicsClientId=robot.client)
        want_pos, want_orn = p.multiplyTransforms(state[4], state[5], *grasp)
        got_pos, got_orn = p.getBasePositionAndOrientation(held.body_id,
                                                           physicsClientId=robot.client)
        assert np.allclose(got_pos, want_pos, atol=1e-6)
        # q and -q are the same rotation
        assert min(np.abs(np.subtract(got_orn, want_orn)).max(),
                   np.abs(np.add(got_orn, want_orn)).max()) < 1e-6


def test_held_box_must_be_dynamic(robot):
    """The guard for the static-static gotcha: mass > 0."""
    held = attach_held(robot, CUBE, *centred_grasp(CUBE))
    assert p.getDynamicsInfo(held.body_id, -1, physicsClientId=robot.client)[0] > 0


def test_held_box_inside_the_fingers_is_free(robot):
    attach_held(robot, TALL_BLOCK, *centred_grasp(TALL_BLOCK))
    assert is_valid(robot, [0.0] * robot.dof)


def test_held_box_through_a_scene_box_is_a_collision(robot):
    """A small box placed where only the held object's far end is (beyond the
    fingertips). Without the held object the same configuration is free."""
    home = [0.0] * robot.dof
    set_config(robot, home)
    # Tall block centre is 12.5 mm out along tcp z, its far end 37.5 mm; fingertips
    # end 10 mm out. An 8 mm cube centred 30 mm out touches only the block.
    target = tcp_point_world(robot, (0.0, 0.0, 0.030))
    box = make_box(robot.client, [0.004] * 3, target)
    assert is_valid(robot, home), "the probe box must not touch the bare gripper"
    attach_held(robot, TALL_BLOCK, *centred_grasp(TALL_BLOCK))
    assert not is_valid(robot, home)
    contacts = p.getContactPoints(bodyA=robot.held.body_id, bodyB=box,
                                  physicsClientId=robot.client)
    assert any(c[8] < 0 for c in contacts)
    detach_held(robot)
    assert is_valid(robot, home)


def test_held_box_through_the_floor_is_a_collision(robot):
    """Find (seeded) configs where the bare robot is free but the held block's far end
    dips below the floor top. Every one of them must be reported as a collision, with
    the floor among the held object's contacts."""
    floor, floor_top = add_floor(robot.client, robot)
    attach_held(robot, TALL_BLOCK, *centred_grasp(TALL_BLOCK))
    held = robot.held
    found = 0
    for config in random_configs(robot, 4000, seed=3):
        set_config(robot, config)
        low = p.getAABB(held.body_id, -1, physicsClientId=robot.client)[0][2]
        if low > floor_top - 0.005:
            continue
        # the robot itself (gripper included) must be clear of everything
        p.performCollisionDetection(physicsClientId=robot.client)
        if any(c[8] < 0 for c in p.getContactPoints(bodyA=robot.body_id,
                                                    physicsClientId=robot.client)):
            continue
        assert in_collision(robot)
        floor_contacts = p.getContactPoints(bodyA=held.body_id, bodyB=floor,
                                            physicsClientId=robot.client)
        assert any(c[8] < 0 for c in floor_contacts)
        found += 1
        if found >= 5:
            break
    assert found > 0, "no config put only the held block below the floor; widen the search"


def test_held_box_against_the_arm_is_a_collision(robot):
    """Held object vs arm links stays active (some random config must make the block
    hit the arm), and it never reports a contact with the links it is filtered from."""
    attach_held(robot, TALL_BLOCK, *centred_grasp(TALL_BLOCK))
    held = robot.held
    ignored = {robot.links[n] for n in HELD_IGNORED_LINKS}
    for config in random_configs(robot, 4000, seed=4):
        set_config(robot, config)
        p.performCollisionDetection(physicsClientId=robot.client)
        hits = [c for c in p.getContactPoints(bodyA=held.body_id, bodyB=robot.body_id,
                                              physicsClientId=robot.client) if c[8] < 0]
        assert not ({c[4] for c in hits} & ignored)
        if hits:
            assert in_collision(robot)
            return
    pytest.fail("held block never touched the arm in 4000 configs")


def test_detach_restores_the_gripper_only_verdicts(robot):
    configs = random_configs(robot, 200, seed=5)
    before = [is_valid(robot, q) for q in configs]
    attach_held(robot, CUBE, *centred_grasp(CUBE))
    detach_held(robot)
    assert [is_valid(robot, q) for q in configs] == before
