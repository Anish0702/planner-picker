"""Tests for the MuJoCo replay world.

The important one is the cross-engine check: the replay is only trustworthy if
MuJoCo sees the same robot in the same place as the PyBullet checker that produced
the data, and never finds a collision PyBullet missed.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

mujoco = pytest.importorskip("mujoco")

from src.sim.scene import benchmark_scene  # noqa: E402
from src.viz.mujoco_world import (  # noqa: E402
    build_world, densify, min_signed_distance, set_config, tube_mesh,
)


def test_densify_keeps_endpoints_and_step_limit():
    path = [[0.0] * 6, [1.0, 0, 0, 0, 0, 0], [1.0, -0.5, 0, 0, 0, 0]]
    dense = densify(path, max_step=0.1)
    assert np.allclose(dense[0], path[0]) and np.allclose(dense[-1], path[-1])
    assert np.max(np.abs(np.diff(dense, axis=0))) <= 0.1 + 1e-9


def test_tube_mesh_shape():
    points = np.c_[np.linspace(0, 0.2, 50), np.zeros(50), np.full(50, 0.3)]
    vertices, faces = tube_mesh(points, radius=0.003, sides=8)
    assert vertices.shape == (50 * 8, 3)
    assert faces.shape == ((50 - 1) * 8 * 2, 3)
    # Every vertex sits exactly one radius from the polyline's axis.
    assert np.allclose(np.hypot(vertices[:, 1], vertices[:, 2] - 0.3), 0.003)


def test_trail_never_creates_contacts():
    trail = np.c_[np.linspace(-0.3, 0.3, 40), np.zeros(40), np.full(40, 0.2)]  # through the arm
    model = build_world(trail=trail)
    data = mujoco.MjData(model)
    set_config(model, data, [0.0] * 6)
    assert min_signed_distance(data) == float("inf")


def test_mujoco_agrees_with_pybullet():
    """Same FK, and MuJoCo never flags a collision that PyBullet allowed."""
    import pybullet as p

    from src.sim.robot import is_valid, load_robot
    from src.sim.robot import set_config as pb_set_config
    from src.sim.scene import add_floor, build_scene

    scene = benchmark_scene()
    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, REPO_ROOT / "robot" / "mycobot_280_pi.urdf")
        add_floor(client, robot)
        build_scene(client, scene)
        model = build_world(scene)
        data = mujoco.MjData(model)
        flange = model.body("joint6_flange").id

        rng = np.random.default_rng(1)
        agree = 0
        for _ in range(300):
            q = rng.uniform(robot.lower, robot.upper)
            set_config(model, data, q)
            pb_set_config(robot, q.tolist())
            pb_flange = np.array(p.getLinkState(robot.body_id, 6, physicsClientId=client)[4])
            assert np.allclose(pb_flange, data.xpos[flange], atol=1e-6)

            pb_ok = is_valid(robot, q.tolist())
            mj_ok = min_signed_distance(data) >= 0
            assert not (pb_ok and not mj_ok), f"MuJoCo collision PyBullet missed at {q}"
            agree += pb_ok == mj_ok
        assert agree / 300 > 0.9
    finally:
        p.disconnect(client)


def test_visual_model_is_render_only():
    """The real link meshes + gripper (robot/visual) must not change contacts or FK:
    every visual geom has contype/conaffinity 0 and the planning hulls still collide."""
    from src.viz.mujoco_world import HULL_GROUP, VISUAL_DIR

    if not (VISUAL_DIR / "manifest.json").is_file():
        pytest.skip("robot/visual not built (scripts/15_build_visual_model.py)")
    scene = benchmark_scene()
    visual, hulls = build_world(scene, visual=True), build_world(scene, visual=False)
    names = [visual.geom(i).name for i in range(visual.ngeom)]
    vis_ids = [i for i, n in enumerate(names) if n.startswith("vis_")]
    # 8 arm meshes + 1 gripper, every one contact-free
    assert len(vis_ids) == 9 and "vis_gripper" in names
    assert all(visual.geom_contype[i] == 0 and visual.geom_conaffinity[i] == 0 for i in vis_ids)
    robot_hulls = [i for i in range(visual.ngeom)       # base hulls sit in the world body
                   if visual.geom_type[i] == mujoco.mjtGeom.mjGEOM_MESH
                   and not names[i].startswith("vis_")]
    assert len(robot_hulls) == 8
    assert all(visual.geom_group[i] == HULL_GROUP and visual.geom_contype[i] == 1
               for i in robot_hulls)
    assert visual.body(visual.geom_bodyid[visual.geom("vis_gripper").id]).name == "joint6_flange"

    d_vis, d_hull = mujoco.MjData(visual), mujoco.MjData(hulls)
    rng = np.random.default_rng(2)
    for _ in range(100):
        q = rng.uniform(hulls.jnt_range[:, 0], hulls.jnt_range[:, 1])
        set_config(visual, d_vis, q)
        set_config(hulls, d_hull, q)
        assert np.allclose(d_vis.xpos[: hulls.nbody], d_hull.xpos, atol=1e-12)
        assert min_signed_distance(d_vis) == min_signed_distance(d_hull)
