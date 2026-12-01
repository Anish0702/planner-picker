"""Tests for the scene generators and the batch runner's task logic."""

from __future__ import annotations

import sys
from pathlib import Path

import pybullet as p
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import load_config  # noqa: E402
from src.planning.batch import (  # noqa: E402
    main_tasks, planner_order, problems_needing_retry, retry_tasks,
)
from src.sim.generators import (  # noqa: E402
    BASE_CLEARANCE, Difficulty, base_object_count, boxes_overlap, check_scene, generate_scene,
    level_schedule, scene_seed,
    xy_distance_to_origin,
    yaw_quaternion,
)
from src.sim.scene import Box  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"
FLOOR_TOP = -0.034


# ---------------------------------------------------------------- geometry


def test_distance_from_axis_to_box_footprint():
    box = Box(position=[0.3, 0.0, 0.0], size=[0.1, 0.1, 0.1])
    assert xy_distance_to_origin(box) == pytest.approx(0.25)
    covering = Box(position=[0.0, 0.0, 0.0], size=[0.1, 0.1, 0.1])
    assert xy_distance_to_origin(covering) == 0.0


def test_distance_respects_yaw():
    # A long thin box pointing at the axis gets much closer than the same box sideways.
    along = Box(position=[0.3, 0.0, 0.0], size=[0.4, 0.02, 0.1], orientation=yaw_quaternion(0.0))
    across = Box(position=[0.3, 0.0, 0.0], size=[0.4, 0.02, 0.1],
                 orientation=yaw_quaternion(1.5707963))
    assert xy_distance_to_origin(along) == pytest.approx(0.1)
    assert xy_distance_to_origin(across) == pytest.approx(0.29, abs=1e-6)


# ---------------------------------------------------------------- generators


@pytest.mark.parametrize("family", ["table", "shelf", "bin", "fixture"])
def test_generation_is_deterministic(family):
    seed = scene_seed(family, 3, 0)
    assert generate_scene(family, 3, seed, FLOOR_TOP) == generate_scene(family, 3, seed, FLOOR_TOP)


@pytest.mark.parametrize("family", ["table", "shelf", "bin", "fixture"])
def test_generated_objects_stay_clear_of_the_base_and_on_the_floor(family):
    for index in range(20):
        scene = generate_scene(family, index, scene_seed(family, index, 0), FLOOR_TOP)
        for box in scene.objects:
            assert xy_distance_to_origin(box) >= BASE_CLEARANCE - 1e-9
            assert box.position[2] - box.size[2] / 2 >= FLOOR_TOP - 1e-9


def test_check_scene_rejects_a_box_through_the_base():
    from src.sim.robot import load_robot
    from src.sim.scene import Scene, add_floor, build_scene

    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, URDF)
        add_floor(client, robot)
        bad = Scene("x", "table", 0, [Box(position=[0.05, 0.0, 0.0], size=[0.05, 0.05, 0.05])])
        ok, _, reason = check_scene(robot, build_scene(client, bad), n_samples=50)
        assert not ok and "base" in reason
    finally:
        p.disconnect(client)


# ---------------------------------------------------------------- batch task logic


def test_planner_order_is_a_stable_rotation():
    planners = ("A", "B", "C", "D", "E")
    order = planner_order("table-00001-p004", planners)
    assert sorted(order) == list(planners)
    assert order == planner_order("table-00001-p004", planners)


def test_main_tasks_skip_finished_runs():
    config = load_config()
    all_tasks = main_tasks("s-p000", config, done=set())
    assert len(all_tasks) == len(config.planners) * config.repeats
    first = all_tasks[0]
    remaining = main_tasks("s-p000", config, done={("s-p000", first.planner, first.repeat, "main")})
    assert len(remaining) == len(all_tasks) - 1 and first not in remaining


def test_retry_only_when_every_main_run_failed():
    config = load_config()

    def rows(problem_id, solved_flags):
        return [{"problem_id": problem_id, "stage": "main", "solved_exact": s}
                for s in solved_flags]

    n = len(config.planners) * config.repeats
    logged = (rows("all-fail", ["0"] * n) + rows("one-win", ["0"] * (n - 1) + ["1"])
              + rows("incomplete", ["0"] * (n - 1)))
    assert problems_needing_retry(logged, config) == {"all-fail"}
    assert len(retry_tasks("all-fail", config, done=set())) == len(config.planners)


# ---------------------------------------------------------------- difficulty knobs

import json  # noqa: E402

from src.sim.generators import V1, Difficulty  # noqa: E402

HARD = Difficulty(name="hard", near_base=2, near_base_clearance=0.07,
                  pillar_width=(0.06, 0.12), pillar_height=(0.30, 0.45),
                  extra_boxes=3, overhangs=1)


@pytest.mark.parametrize("family", ["table", "shelf", "bin", "fixture"])
def test_v1_difficulty_adds_nothing(family):
    seed = scene_seed(family, 5, 0)
    assert generate_scene(family, 5, seed, FLOOR_TOP, V1) == generate_scene(family, 5, seed, FLOOR_TOP)


@pytest.mark.parametrize("family", ["table", "shelf", "bin", "fixture"])
def test_difficulty_extras_come_after_the_same_base_layout(family):
    seed = scene_seed(family, 2, 0)
    base = generate_scene(family, 2, seed, FLOOR_TOP).objects
    hard = generate_scene(family, 2, seed, FLOOR_TOP, HARD).objects
    # 2 pillars + 3 boxes + overhang (board and post)
    assert hard[: len(base)] == base and len(hard) == len(base) + 2 + 3 + 2


def test_pillars_sit_in_the_near_base_band():
    for index in range(20):
        objects = generate_scene("table", index, scene_seed("table", index, 0), FLOOR_TOP,
                                 Difficulty(near_base=3, near_base_clearance=0.07)).objects
        for box in objects[-3:]:
            assert 0.07 - 1e-9 <= xy_distance_to_origin(box) <= 0.07 + 0.05 + 1e-9
            assert box.position[2] - box.size[2] / 2 == pytest.approx(FLOOR_TOP)


def test_overhang_reaches_over_the_base_but_its_post_does_not_touch_it():
    for index in range(20):
        objects = generate_scene("table", index, scene_seed("table", index, 0), FLOOR_TOP,
                                 Difficulty(overhangs=1)).objects
        board, post = objects[-2:]
        assert xy_distance_to_origin(board) < BASE_CLEARANCE      # hangs near/over the base
        assert xy_distance_to_origin(post) >= BASE_CLEARANCE - 1e-9
        board_bottom = board.position[2] - board.size[2] / 2
        post_top = post.position[2] + post.size[2] / 2
        assert post_top == pytest.approx(board_bottom)            # post holds the board up
        assert post.position[2] - post.size[2] / 2 == pytest.approx(FLOOR_TOP)


def test_difficulty_config_round_trips():
    levels = json.loads((REPO_ROOT / "configs" / "difficulty_v2.json").read_text())["levels"]
    parsed = [Difficulty.from_dict(d) for d in levels]
    assert parsed[0] == V1
    assert [Difficulty.from_dict(d.to_dict()) for d in parsed] == parsed


# ---------------------------------------------------------------- level schedule


def test_equal_weights_schedule_is_plain_cycling():
    # Keeps pilot v2 (no weights in its config) rebuilding exactly as before.
    assert level_schedule([1, 1, 1, 1], 10) == [i % 4 for i in range(10)]


def test_weighted_schedule_matches_weights_and_interleaves():
    schedule = level_schedule([15, 30, 25, 30], 20)
    assert [schedule.count(i) for i in range(4)] == [3, 6, 5, 6]
    # interleaved, not blocks: no level runs more than twice in a row
    assert all(not (a == b == c) for a, b, c in zip(schedule, schedule[1:], schedule[2:]))


# ---------------------------------------------------------------- bin and fixture


@pytest.mark.parametrize("family", ["bin", "fixture"])
def test_new_family_panels_are_thick_enough_and_within_reach(family):
    # Thin panels could be jumped by the 8 mm validity step. The far side of a bin or
    # fixture may lie past the arm's reach, but its near side must not.
    for index in range(200):
        objects = generate_scene(family, index, scene_seed(family, index, 0), FLOOR_TOP).objects
        assert all(min(box.size) >= 0.015 - 1e-9 for box in objects)
        assert min(xy_distance_to_origin(box) for box in objects) <= 0.22 + 1e-9


def test_bin_walls_are_equal_and_nothing_inside_sticks_out():
    for index in range(20):
        objects = generate_scene("bin", index, scene_seed("bin", index, 0), FLOOR_TOP).objects
        wall_heights = {round(w.size[2], 9) for w in objects[:4]}
        assert len(wall_heights) == 1
        wall_h = objects[0].size[2]
        assert all(b.size[2] <= wall_h + 1e-9 for b in objects[4:])


def test_boxes_overlap_detects_yawed_intersections_only():
    a = Box(position=[0.2, 0.0, 0.05], size=[0.1, 0.02, 0.1])
    crossing = Box(position=[0.2, 0.0, 0.05], size=[0.1, 0.02, 0.1],
                   orientation=yaw_quaternion(1.5707963))
    beside = Box(position=[0.2, 0.05, 0.05], size=[0.1, 0.02, 0.1])
    above = Box(position=[0.2, 0.0, 0.2], size=[0.1, 0.02, 0.1])
    assert boxes_overlap(a, crossing)
    assert not boxes_overlap(a, beside)
    assert not boxes_overlap(a, above)


def test_bin_items_stay_out_of_the_divider():
    for index in range(200):
        objects = generate_scene("bin", index, scene_seed("bin", index, 0), FLOOR_TOP).objects
        wall_h = objects[0].size[2]
        rest = objects[4:]
        dividers = [b for b in rest if abs(b.size[2] - 0.8 * wall_h) < 1e-9]
        items = [b for b in rest if b not in dividers]
        assert not any(boxes_overlap(i, d) for i in items for d in dividers)


def test_fixture_pins_never_pierce_the_clamp_bar():
    for index in range(200):
        objects = generate_scene("fixture", index, scene_seed("fixture", index, 0),
                                 FLOOR_TOP).objects
        # Plate and two blocks come first, then the clamp (post, bar) if any, then the pins.
        clamped = len(objects) > 4 and abs(objects[4].size[2] - 0.015) < 1e-9
        if clamped:
            assert not any(boxes_overlap(pin, objects[4]) for pin in objects[5:])


@pytest.mark.parametrize("family", ["table", "shelf", "bin", "fixture"])
def test_base_object_count_matches_the_family_layout(family):
    seed = scene_seed(family, 4, 0)
    assert base_object_count(family, seed, FLOOR_TOP) == len(
        generate_scene(family, 4, seed, FLOOR_TOP).objects)


@pytest.mark.parametrize("family", ["shelf", "bin", "fixture"])
def test_difficulty_extras_rarely_cut_into_the_family_layout(family):
    hard = Difficulty(name="hard", overhangs=1, overhang_height=(0.26, 0.36), extra_boxes=4,
                      near_base=1, near_base_clearance=0.07, pillar_width=(0.06, 0.12),
                      pillar_height=(0.30, 0.45))
    clashes = 0
    for index in range(100):
        seed = scene_seed(family, index, 0)
        objects = generate_scene(family, index, seed, FLOOR_TOP, hard).objects
        n = base_object_count(family, seed, FLOOR_TOP)
        clashes += any(boxes_overlap(e, b) for e in objects[n:] for b in objects[:n])
    assert clashes <= 5    # only when 20 redraws all failed


def test_retry_rule_accepts_int_solved_flags():
    config = load_config()
    rows = [{"problem_id": "p", "stage": "main", "solved_exact": 1}] + [
        {"problem_id": "p", "stage": "main", "solved_exact": 0}] * (
        len(config.planners) * config.repeats - 1)
    assert problems_needing_retry(rows, config) == set()
