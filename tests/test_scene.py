"""Tests for scene files: they must reload exactly, and rebuild into PyBullet bodies."""

from __future__ import annotations

import sys
from pathlib import Path

import pybullet as p
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.sim.scene import (  # noqa: E402
    FLOOR_TOP_Z, Box, Scene, benchmark_scene, build_scene, clear_scene,
)


def test_scene_json_round_trip(tmp_path):
    scene = benchmark_scene()
    loaded = Scene.load(scene.save(tmp_path))
    assert loaded == scene


def test_unknown_family_is_rejected():
    with pytest.raises(ValueError):
        Scene("x", "kitchen", 0, [])


def test_box_volume_uses_full_edge_lengths():
    assert Box(position=[0, 0, 0], size=[0.1, 0.2, 0.3]).volume == pytest.approx(0.006)


URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"


def test_floor_blocks_moving_links_but_not_the_base():
    """The base rests on the floor permanently, so it must not count as a contact.
    A shoulder bent hard forward puts the arm below the mounting plane and must."""
    from src.sim.robot import is_valid, load_robot
    from src.sim.scene import add_floor, fixed_base_links

    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, URDF)
        assert fixed_base_links(robot) == [-1, 0]
        assert is_valid(robot, [0.0, 1.6, 1.2, 0.0, 0.0, 0.0])   # below plane, no floor yet
        _, floor_top = add_floor(client, robot)
        assert floor_top == pytest.approx(FLOOR_TOP_Z, abs=5e-4)
        assert is_valid(robot, [0.0] * 6)
        assert is_valid(robot, [2.5, 0.0, 0.0, 0.0, 0.0, 0.0])     # base rotation is fine
        assert not is_valid(robot, [0.0, 1.6, 1.2, 0.0, 0.0, 0.0])
    finally:
        p.disconnect(client)


def test_build_and_clear_scene():
    client = p.connect(p.DIRECT)
    try:
        bodies = build_scene(client, benchmark_scene())
        assert len(bodies) == 5
        assert p.getNumBodies(physicsClientId=client) == 5
        clear_scene(client, bodies)
        assert p.getNumBodies(physicsClientId=client) == 0
    finally:
        p.disconnect(client)
