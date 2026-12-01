"""A scene is a list of box obstacles around the arm, stored as one JSON file.

The JSON file is the source of truth (scenes are never deleted). PyBullet
bodies are rebuilt from it in each worker, so any scene can be reloaded exactly.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pybullet as p

SCENE_SCHEMA_VERSION = 1
FAMILIES = {"shelf", "table", "bin", "fixture", "dev"}   # "dev" only ever lives in data/dev/


@dataclass
class Box:
    position: list[float]              # centre, metres, robot base frame
    size: list[float]                  # full edge lengths x, y, z in metres
    orientation: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0, 1.0])  # quat xyzw
    type: str = "box"

    @property
    def volume(self) -> float:
        return self.size[0] * self.size[1] * self.size[2]


@dataclass
class Scene:
    scene_id: str
    family: str
    seed: int
    objects: list[Box]
    schema_version: int = SCENE_SCHEMA_VERSION

    def __post_init__(self):
        if self.family not in FAMILIES:
            raise ValueError(f"unknown scene family {self.family!r}")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Scene":
        objects = [Box(**{k: v for k, v in o.items()}) for o in d["objects"]]
        return cls(d["scene_id"], d["family"], d["seed"], objects, d["schema_version"])

    def save(self, scenes_dir: str | Path) -> Path:
        path = Path(scenes_dir) / f"{self.scene_id}.json"
        path.write_text(json.dumps(self.to_dict(), indent=1))
        return path

    @classmethod
    def load(cls, path: str | Path) -> "Scene":
        return cls.from_dict(json.loads(Path(path).read_text()))


def build_scene(client: int, scene: Scene) -> list[int]:
    """Create one static PyBullet body per box. Returns the body ids."""
    bodies = []
    for box in scene.objects:
        if box.type != "box":
            raise ValueError(f"unsupported object type {box.type!r}")
        half = [s / 2 for s in box.size]
        shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=half, physicsClientId=client)
        bodies.append(p.createMultiBody(baseCollisionShapeIndex=shape,
                                        basePosition=box.position,
                                        baseOrientation=box.orientation,
                                        physicsClientId=client))
    return bodies


FLOOR_THICKNESS = 0.05
# Floor top in metres, as add_floor() computes it from the base link's PyBullet AABB.
# Kept as a constant so code without PyBullet (the MuJoCo replay) uses the same floor;
# test_scene.py fails if the two ever drift apart.
FLOOR_TOP_Z = -0.034


def add_floor(client: int, robot) -> tuple[int, float]:
    """The mounting surface, as an obstacle for every *moving* link.

    Without it, planners happily swing links below the table: physically impossible
    paths counted as successes. A plain floor cannot be used either, because the base
    rests on it and any contact means invalid. So: put the floor's top at the bottom
    of the base link (z = -0.034 m for this URDF, not 0), and switch off collision
    between the floor and the links rigidly fixed to the base. Moving links still
    collide with it.

    Added once per PyBullet client; it does not change between scenes. Returns the
    floor body id and the z of its top surface, which scene generators rest objects on.
    """
    floor_top = p.getAABB(robot.body_id, -1, physicsClientId=client)[0][2]
    shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=[1.0, 1.0, FLOOR_THICKNESS / 2],
                                   physicsClientId=client)
    floor = p.createMultiBody(baseCollisionShapeIndex=shape,
                              basePosition=[0.0, 0.0, floor_top - FLOOR_THICKNESS / 2],
                              physicsClientId=client)
    for link in fixed_base_links(robot):
        p.setCollisionFilterPair(robot.body_id, floor, link, -1, 0, physicsClientId=client)
    return floor, floor_top


def fixed_base_links(robot) -> list[int]:
    """The base (-1) plus every link joined to it only through fixed joints."""
    fixed = [-1]
    for index in range(p.getNumJoints(robot.body_id, physicsClientId=robot.client)):
        info = p.getJointInfo(robot.body_id, index, physicsClientId=robot.client)
        joint_type, parent = info[2], info[16]
        if joint_type == p.JOINT_FIXED and parent in fixed:
            fixed.append(index)
    return fixed


def clear_scene(client: int, bodies: list[int]) -> None:
    for body in bodies:
        p.removeBody(body, physicsClientId=client)


def benchmark_scene() -> Scene:
    """The hand-made 5-box scene from 02_load_robot.py, as a Scene object.

    Its shelf (object 2) cuts the free space into disconnected regions, which is why
    4 of 10 random problems in it are unsolvable. Useful as a dev fixture, not as data.
    """
    def box(half, pos):
        return Box(position=pos, size=[2 * h for h in half])

    return Scene("dev-bench-0000", "dev", 0, [
        box([0.08, 0.02, 0.10], [0.15, 0.00, 0.10]),
        box([0.02, 0.08, 0.10], [0.00, 0.15, 0.10]),
        box([0.10, 0.10, 0.01], [0.10, 0.10, 0.22]),
        box([0.03, 0.03, 0.06], [-0.12, 0.08, 0.06]),
        box([0.03, 0.03, 0.06], [0.08, -0.14, 0.06]),
    ])
