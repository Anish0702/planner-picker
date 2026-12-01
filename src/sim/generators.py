"""Randomized scene families, sized to the myCobot 280's short reach (~0.28 m).

Each generator is a pure function of its seed, so `generate_scene(family, index, seed,
floor_top)` always rebuilds the exact same scene. Positions are in the robot base frame;
objects rest on the floor top returned by `add_floor` (z = -0.034 m for this URDF).

A generated scene is only accepted after `check_scene` passes on the real robot: no
obstacle may touch the base (the base would then be in contact forever and every
configuration invalid), and enough free space must remain for problems to be sampled.
"""

from __future__ import annotations

import math
import zlib
from dataclasses import asdict, dataclass, replace

import numpy as np
import pybullet as p

from src.sim.robot import Robot, is_valid
from src.sim.scene import Box, Scene, fixed_base_links

# m, nearest any obstacle may come to the base axis (xy). The base plate is
# ±0.059 x ±0.079 m, so its corners sit ~0.099 m out; +1 cm margin.
BASE_CLEARANCE = 0.11
MIN_FREE_FRACTION = 0.05       # reject scenes where <5% of random configs are valid
MIN_PANEL = 0.015              # m; thinner panels risk being jumped by the 8 mm check step


def yaw_quaternion(yaw: float) -> list[float]:
    """Rotation about z only, as quaternion xyzw."""
    return [0.0, 0.0, math.sin(yaw / 2), math.cos(yaw / 2)]


def xy_distance_to_origin(box: Box) -> float:
    """Distance in the xy plane from the base axis to a box's footprint.

    Moves the origin into the box's own (yawed) frame, then measures how far it is
    outside the box's half-extents. Zero means the footprint covers the axis.
    """
    yaw = 2 * math.atan2(box.orientation[2], box.orientation[3])
    dx, dy = -box.position[0], -box.position[1]
    local_x = math.cos(yaw) * dx + math.sin(yaw) * dy
    local_y = -math.sin(yaw) * dx + math.cos(yaw) * dy
    out_x = max(abs(local_x) - box.size[0] / 2, 0.0)
    out_y = max(abs(local_y) - box.size[1] / 2, 0.0)
    return math.hypot(out_x, out_y)


def scene_seed(family: str, index: int, attempt: int) -> int:
    """Seed for one generation attempt. Stable across processes (crc32, not hash())."""
    return zlib.crc32(f"{family}/{index}/{attempt}".encode())


# ---------------------------------------------------------------- difficulty knobs


@dataclass(frozen=True)
class Difficulty:
    """Extra obstacles added on top of a family's normal layout to make scenes harder.

    Pilot v1 scenes were too easy (nothing unsolved, max 0.5 s). The main thing that
    makes a problem unsolvable is a tall box close to the base: joint1 cannot wrap
    around, so the upright arm cannot sweep past it and joint1's range is cut in two.
    So the two knobs are:
      near_base         tall "pillar" boxes placed close to the base axis
      extra_boxes       more table-style boxes anywhere in reach (clutter density)
      overhangs         a board on a post, reaching over the base at shoulder height
                        (like the dev-bench shelf, which left 4/10 problems unsolvable)
    The default (all zero) adds nothing and draws nothing from the rng, so v1 scenes
    are rebuilt exactly.
    """
    name: str = "v1"
    near_base: int = 0                         # number of near-base pillars
    near_base_clearance: float = BASE_CLEARANCE  # m, closest a pillar may come to the axis
    near_base_band: float = 0.05               # m, pillars sit within clearance + band
    pillar_width: tuple[float, float] = (0.03, 0.06)    # m, footprint edge range
    pillar_height: tuple[float, float] = (0.12, 0.25)   # m
    extra_boxes: int = 0                       # extra clutter boxes
    overhangs: int = 0                         # boards reaching over the base
    overhang_height: tuple[float, float] = (0.18, 0.28)  # m above the floor, board top

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Difficulty":
        d = dict(d)
        for key in ("pillar_width", "pillar_height", "overhang_height"):
            if key in d:
                d[key] = tuple(d[key])
        return cls(**d)


V1 = Difficulty()


def level_schedule(weights: list[float], n: int) -> list[int]:
    """Which level each of n scenes gets, in proportion to `weights`, evenly interleaved.

    Smooth weighted round-robin: every step each level earns its weight in credit, the
    level with the most credit is picked and pays back the total. Over any stretch the
    counts track the weights as closely as whole numbers allow, so a short pilot gets
    a fair mix too. With equal weights this is plain index % len(weights), which keeps
    pilot v2 scenes rebuildable.
    """
    credit = [0.0] * len(weights)
    total = sum(weights)
    schedule = []
    for _ in range(n):
        credit = [c + w for c, w in zip(credit, weights)]
        pick = max(range(len(weights)), key=lambda i: (credit[i], -i))
        credit[pick] -= total
        schedule.append(pick)
    return schedule


def near_base_pillars(rng: np.random.Generator, floor_top: float,
                      d: Difficulty) -> list[Box]:
    """Tall boxes whose footprint lies `clearance`..`clearance + band` from the axis."""
    clearance, band = d.near_base_clearance, d.near_base_band
    pillars: list[Box] = []
    while len(pillars) < d.near_base:
        width, depth = rng.uniform(*d.pillar_width, size=2)
        height = rng.uniform(*d.pillar_height)
        # centre radius: footprint edge + up to half the widest footprint
        radius = rng.uniform(clearance, clearance + band + d.pillar_width[1] / 2)
        angle = rng.uniform(-math.pi, math.pi)
        box = Box(position=[radius * math.cos(angle), radius * math.sin(angle),
                            floor_top + height / 2],
                  size=[float(width), float(depth), float(height)],
                  orientation=yaw_quaternion(rng.uniform(-math.pi, math.pi)))
        if clearance <= xy_distance_to_origin(box) <= clearance + band:
            pillars.append(box)
    return pillars


def overhang(rng: np.random.Generator, floor_top: float, d: Difficulty) -> list[Box]:
    """A horizontal board held up by one post, its inner edge at or past the base axis.

    Local frame: +x points away from the robot. The board spans x = inner..inner+length,
    so a negative `inner` means it hangs right over the base. The post stands under the
    far end and must stay BASE_CLEARANCE from the axis like every floor object.
    """
    t, post = 0.02, 0.03
    while True:
        yaw = rng.uniform(-math.pi, math.pi)
        length, width = rng.uniform(0.10, 0.22, size=2)
        inner = rng.uniform(-0.05, 0.08)
        top = rng.uniform(*d.overhang_height)
        post_x = inner + length - post / 2
        if post_x - post / 2 >= BASE_CLEARANCE:
            break
    board = ((inner + length / 2, 0.0, top - t / 2), (length, width, t))
    stand = ((post_x, 0.0, (top - t) / 2), (post, post, top - t))
    return [_to_world(centre, size, yaw, floor_top) for centre, size in (board, stand)]


def random_table_box(rng: np.random.Generator, floor_top: float) -> Box:
    """One box standing on the table 0.12-0.30 m out, kept clear of the base."""
    while True:
        width, depth = rng.uniform(0.03, 0.10, size=2)
        height = rng.uniform(0.03, 0.20)
        radius = rng.uniform(0.12, 0.30)
        angle = rng.uniform(-math.pi, math.pi)
        box = Box(position=[radius * math.cos(angle), radius * math.sin(angle),
                            floor_top + height / 2],
                  size=[float(width), float(depth), float(height)],
                  orientation=yaw_quaternion(rng.uniform(-math.pi, math.pi)))
        if xy_distance_to_origin(box) >= BASE_CLEARANCE:
            return box


def _footprint_corners(box: Box) -> np.ndarray:
    yaw = 2 * math.atan2(box.orientation[2], box.orientation[3])
    c, s = math.cos(yaw), math.sin(yaw)
    hx, hy = box.size[0] / 2, box.size[1] / 2
    local = np.array([[hx, hy], [-hx, hy], [-hx, -hy], [hx, -hy]])
    return local @ np.array([[c, s], [-s, c]]) + np.array(box.position[:2])


def boxes_overlap(a: Box, b: Box) -> bool:
    """True if two yaw-only boxes intersect: their z ranges overlap and, in xy, no edge
    direction of either footprint separates them (separating axis test)."""
    if abs(a.position[2] - b.position[2]) >= (a.size[2] + b.size[2]) / 2:
        return False
    ca, cb = _footprint_corners(a), _footprint_corners(b)
    for corners in (ca, cb):
        for edge in (corners[1] - corners[0], corners[3] - corners[0]):
            axis = np.array([-edge[1], edge[0]])
            pa, pb = ca @ axis, cb @ axis
            if pa.max() <= pb.min() or pb.max() <= pa.min():
                return False
    return True


def _draw_clear_of(base: list[Box], draw, tries: int = 20) -> list[Box]:
    """Redraw an extra until it doesn't cut into the family's own objects.

    An overhang post through a bin or a box through a fixture plate is not a scene
    anyone would build, and it would blur the families. After `tries` the last draw
    is kept, so a crowded layout can't loop forever.
    """
    for _ in range(tries):
        new = draw()
        if not any(boxes_overlap(n, b) for n in new for b in base):
            break
    return new


def difficulty_objects(rng: np.random.Generator, floor_top: float,
                       difficulty: Difficulty, base: list[Box] | None = None) -> list[Box]:
    """The extra boxes a difficulty level asks for. Empty (and no rng draws) for V1.

    Each extra is drawn clear of `base` (the family's own layout), see _draw_clear_of.
    """
    base = base or []
    one_pillar = replace(difficulty, near_base=1)
    objects: list[Box] = []
    for _ in range(difficulty.near_base):
        objects += _draw_clear_of(base, lambda: near_base_pillars(rng, floor_top, one_pillar))
    for _ in range(difficulty.extra_boxes):
        objects += _draw_clear_of(base, lambda: [random_table_box(rng, floor_top)])
    for _ in range(difficulty.overhangs):
        objects += _draw_clear_of(base, lambda: overhang(rng, floor_top, difficulty))
    return objects


# ---------------------------------------------------------------- table family


def table_objects(rng: np.random.Generator, floor_top: float) -> list[Box]:
    """3-8 boxes standing on the table around the arm. Boxes may overlap each other;
    that is fine for collision, but obstacle_volume then slightly over-counts."""
    n = int(rng.integers(3, 9))
    return [random_table_box(rng, floor_top) for _ in range(n)]


# ---------------------------------------------------------------- shelf family


def shelf_objects(rng: np.random.Generator, floor_top: float) -> list[Box]:
    """An open-fronted shelf unit facing the arm, plus a few items on its boards.

    Built in a local frame where +x points away from the robot and the open front is
    at x = distance, then turned by a random yaw so shelves appear in every direction.
    """
    yaw = rng.uniform(-math.pi, math.pi)
    distance = rng.uniform(0.14, 0.24)      # base axis to the shelf's open front
    width = rng.uniform(0.16, 0.30)
    depth = rng.uniform(0.08, 0.14)
    height = rng.uniform(0.25, 0.45)
    t = rng.uniform(MIN_PANEL, 0.025)       # panel thickness
    n_boards = int(rng.integers(1, 4))      # boards between floor and top

    cx = distance + depth / 2               # centre line of the unit, front to back
    # (centre in local frame, full size) for each panel
    parts = [
        ((cx, -width / 2 + t / 2, height / 2), (depth, t, height)),        # left side
        ((cx, width / 2 - t / 2, height / 2), (depth, t, height)),         # right side
        ((distance + depth - t / 2, 0.0, height / 2), (t, width, height)),  # back
        ((cx, 0.0, height - t / 2), (depth, width, t)),                    # top
    ]
    board_heights = [height * (k + 1) / (n_boards + 1) + rng.uniform(-0.02, 0.02)
                     for k in range(n_boards)]
    for z in board_heights:
        parts.append(((cx, 0.0, z), (depth, width - 2 * t, t)))

    # Items resting on random boards (or on the table inside the unit, z = 0).
    for _ in range(int(rng.integers(0, 4))):
        size = (rng.uniform(0.02, 0.05), rng.uniform(0.02, 0.05), rng.uniform(0.02, 0.06))
        rest_z = float(rng.choice([0.0] + [z + t / 2 for z in board_heights]))
        x = rng.uniform(distance + size[0] / 2, distance + depth - t - size[0] / 2)
        y = rng.uniform(-width / 2 + t + size[1] / 2, width / 2 - t - size[1] / 2)
        parts.append(((x, y, rest_z + size[2] / 2), size))

    return [_to_world(centre, size, yaw, floor_top) for centre, size in parts]


# ---------------------------------------------------------------- bin family


def bin_objects(rng: np.random.Generator, floor_top: float) -> list[Box]:
    """An open-top tote on the table with a few items inside: the "pick from a bin" case.

    Same local frame as the shelf (+x away from the robot, near wall at x = distance).
    The floor is the bin's bottom, so only the walls, an optional divider and the
    items are boxes. Reaching in means coming down over a wall, which is what makes
    bin picks harder than open-table picks.
    """
    yaw = rng.uniform(-math.pi, math.pi)
    # Kept close and shallow so most of the bin floor is within reach (at 0.22 m + 0.18 m
    # deep, the far half of some bins could not be reached at all).
    distance = rng.uniform(0.13, 0.18)      # base axis to the near wall
    width = rng.uniform(0.10, 0.20)         # across, y
    depth = rng.uniform(0.10, 0.15)         # away from the robot, x
    wall_h = rng.uniform(0.06, 0.15)
    t = rng.uniform(MIN_PANEL, 0.025)

    cx = distance + depth / 2
    parts = [
        ((distance + t / 2, 0.0, wall_h / 2), (t, width, wall_h)),           # near wall
        ((distance + depth - t / 2, 0.0, wall_h / 2), (t, width, wall_h)),   # far wall
        ((cx, -width / 2 + t / 2, wall_h / 2), (depth, t, wall_h)),          # left wall
        ((cx, width / 2 - t / 2, wall_h / 2), (depth, t, wall_h)),           # right wall
    ]
    # Divider along the middle (y = 0), a bit lower, only in bins wide enough for two
    # compartments that each still fit an item.
    divided = width >= 0.14 and rng.random() < 0.5
    if divided:
        parts.append(((cx, 0.0, wall_h * 0.4), (depth - 2 * t, t, wall_h * 0.8)))

    inner_half = width / 2 - t              # wall inner face to the centre line
    for _ in range(int(rng.integers(0, 5))):
        size = [rng.uniform(0.02, 0.05), rng.uniform(0.02, 0.05), rng.uniform(0.02, 0.06)]
        x = rng.uniform(distance + t + size[0] / 2, distance + depth - t - size[0] / 2)
        if divided:                         # inside one compartment, clear of the divider
            size[1] = min(size[1], inner_half - t / 2 - 1e-3)
            y = float(rng.choice([-1.0, 1.0])) * rng.uniform(t / 2 + size[1] / 2,
                                                             inner_half - size[1] / 2)
        else:
            y = rng.uniform(-inner_half + size[1] / 2, inner_half - size[1] / 2)
        parts.append(((x, y, size[2] / 2), tuple(size)))

    return [_to_world(centre, size, yaw, floor_top) for centre, size in parts]


# ---------------------------------------------------------------- fixture family


def fixture_objects(rng: np.random.Generator, floor_top: float) -> list[Box]:
    """A workholding fixture: a raised plate on two blocks, locating pins, maybe a clamp.

    The gap under the plate and the pins on top give small free pockets close to
    obstacles; the optional clamp (a bar on a post, reaching over the plate) leaves a
    narrow slot above the work, like a toggle clamp holding a part down.
    """
    yaw = rng.uniform(-math.pi, math.pi)
    distance = rng.uniform(0.13, 0.20)      # base axis to the plate's near edge
    length = rng.uniform(0.10, 0.18)        # x
    width = rng.uniform(0.10, 0.20)         # y
    plate_top = rng.uniform(0.04, 0.12)
    plate_t = rng.uniform(MIN_PANEL, min(0.03, plate_top - 0.02))  # blocks stay >= 2 cm tall
    block = rng.uniform(0.02, 0.04)         # support block footprint along x

    cx = distance + length / 2
    under = plate_top - plate_t
    parts = [
        ((cx, 0.0, plate_top - plate_t / 2), (length, width, plate_t)),          # plate
        ((distance + block / 2, 0.0, under / 2), (block, width, under)),         # near block
        ((distance + length - block / 2, 0.0, under / 2), (block, width, under)),  # far block
    ]
    # Clamp first (a post at the far edge, a bar back over the plate), so the pins can
    # be kept below it: a pin through the bar would close the slot that makes a fixture
    # different from a plain table.
    bar = None                              # (x_min, x_max, half_width, gap) of the bar
    if rng.random() < 0.5:
        post = 0.02
        gap = rng.uniform(0.04, 0.10)       # free height between plate and bar
        bar_t = 0.015
        bar_len = rng.uniform(0.5, 0.9) * length
        top = plate_top + gap + bar_t
        post_x = distance + length + post / 2
        parts.append(((post_x, 0.0, top / 2), (post, post, top)))
        parts.append(((post_x - bar_len / 2, 0.0, top - bar_t / 2), (bar_len, post, bar_t)))
        bar = (post_x - bar_len, post_x, post / 2, gap)

    for _ in range(int(rng.integers(2, 6))):  # locating pins / stops on the plate
        pin = rng.uniform(MIN_PANEL, 0.03)
        pin_h = rng.uniform(0.03, 0.10)
        x = rng.uniform(distance + pin / 2, distance + length - pin / 2)
        y = rng.uniform(-width / 2 + pin / 2, width / 2 - pin / 2)
        if bar and x + pin / 2 > bar[0] and x - pin / 2 < bar[1] and abs(y) < bar[2] + pin / 2:
            pin_h = min(pin_h, bar[3] - 0.01)   # under the bar: leave a 1 cm slot
        parts.append(((x, y, plate_top + pin_h / 2), (pin, pin, pin_h)))

    return [_to_world(centre, size, yaw, floor_top) for centre, size in parts]


def _to_world(centre, size, yaw: float, floor_top: float) -> Box:
    """Rotate a local-frame panel about the base axis and lift it onto the floor."""
    x, y, z = centre
    c, s = math.cos(yaw), math.sin(yaw)
    return Box(position=[c * x - s * y, s * x + c * y, floor_top + z],
               size=[float(v) for v in size], orientation=yaw_quaternion(yaw))


# ---------------------------------------------------------------- shared

GENERATORS = {"table": table_objects, "shelf": shelf_objects,
              "bin": bin_objects, "fixture": fixture_objects}


def generate_scene(family: str, index: int, seed: int, floor_top: float,
                   difficulty: Difficulty = V1) -> Scene:
    """The family's normal layout first, then the difficulty extras from the same rng.

    Extras are drawn after the base layout, so the same seed gives the same shelf or
    table at every difficulty, just with more in the way.
    """
    rng = np.random.default_rng(seed)
    base = GENERATORS[family](rng, floor_top)
    return Scene(f"{family}-{index:05d}", family, seed,
                 base + difficulty_objects(rng, floor_top, difficulty, base))


def base_object_count(family: str, seed: int, floor_top: float) -> int:
    """How many of a scene's objects are the family's own layout (they come first).

    Recomputed from the seed rather than stored in the scene JSON, which keeps scene
    schema v1 unchanged. IK targets are taken only from these objects, so a "bin" goal
    is really a bin goal and not a goal on an overhang that happens to be there.
    """
    return len(GENERATORS[family](np.random.default_rng(seed), floor_top))


def check_scene(robot: Robot, obstacles: list[int], n_samples: int = 400,
                seed: int = 0) -> tuple[bool, float, str]:
    """Accept or reject a scene that is already built in the robot's client.

    Returns (ok, free_fraction, reason). The base check uses getClosestPoints because
    PyBullet does not report contacts between a fixed base and static bodies, so a box
    through the base plate would otherwise go unnoticed.
    """
    client = robot.client
    for body in obstacles:
        for link in fixed_base_links(robot):
            if p.getClosestPoints(robot.body_id, body, distance=0.005, linkIndexA=link,
                                  physicsClientId=client):
                return False, 0.0, "obstacle touches the robot base"

    rng = np.random.default_rng(seed)
    valid = sum(is_valid(robot, rng.uniform(robot.lower, robot.upper).tolist())
                for _ in range(n_samples))
    free = valid / n_samples
    if free < MIN_FREE_FRACTION:
        return False, free, f"only {free:.1%} of configurations are free"
    return True, free, "ok"
