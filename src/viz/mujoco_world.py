"""MuJoCo copy of a logged world, for watching and recording runs.

PyBullet generates the data; MuJoCo only replays it. The world built here is the same
robot URDF, the same floor height and the same boxes as the scene JSON, so a logged
path plays back exactly as it was planned. FK matches PyBullet to 0.0000 mm, and
collision verdicts agree except within ±2 mm of contact, where PyBullet is the more
conservative of the two (checked 2026-10-14 on 2000 configs).

Two layers of robot geometry (2026-10-20):
  - the planning hulls from the URDF (geom group 3, hidden in renders) do ALL the
    contact work, so recheck_path still sees exactly the robot the data was made with;
  - the full upstream link meshes plus the adaptive gripper (robot/visual, built by
    scripts/15_build_visual_model.py) are drawn on top. They are render-only:
    contype/conaffinity 0, so they can never create a contact.
"""

from __future__ import annotations

import json
from pathlib import Path

import mujoco
import numpy as np

from src.sim.scene import FLOOR_TOP_Z, Scene

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"
FLANGE_BODY = "joint6_flange"
VISUAL_DIR = REPO_ROOT / "robot" / "visual"

# Geom groups. MuJoCo draws groups 0-2 by default, so the hulls in group 3 are hidden
# (press 3 in the interactive viewer to show them) but still collide.
HULL_GROUP = 3
VISUAL_GROUP = 2

# Colours (RGBA). Robot is white like the real arm; obstacles a muted wood tone.
ROBOT_RGBA = [0.92, 0.92, 0.90, 1.0]
OBSTACLE_RGBA = [0.80, 0.58, 0.38, 1.0]
GRIPPER_RGBA = [0.18, 0.18, 0.19, 1.0]     # the real adaptive gripper is black


def _visual_manifest() -> dict | None:
    path = VISUAL_DIR / "manifest.json"
    return json.loads(path.read_text()) if path.is_file() else None


def _add_visual_mesh(spec: mujoco.MjSpec, body, name: str, file: Path,
                     rgba, pos=(0, 0, 0), quat=(1, 0, 0, 0)) -> None:
    """One render-only mesh geom. contype/conaffinity 0: never in a contact."""
    mesh = spec.add_mesh(name=f"vis_{name}", file=str(file))
    mesh.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL   # not all upstream meshes are closed
    body.add_geom(name=f"vis_{name}", type=mujoco.mjtGeom.mjGEOM_MESH,
                  meshname=f"vis_{name}", pos=list(pos), contype=0, conaffinity=0,
                  quat=list(quat), group=VISUAL_GROUP, rgba=list(rgba), mass=0)


def rpy_to_quat(rpy) -> np.ndarray:
    """URDF rpy (rotations about the FIXED x, y, z axes) as a MuJoCo wxyz quaternion."""
    quat = np.zeros(4)
    mujoco.mju_euler2Quat(quat, np.asarray(rpy, dtype=float), "XYZ")  # upper case = fixed axes
    return quat


def _add_visual_robot(spec: mujoco.MjSpec, manifest: dict) -> None:
    """Full link meshes on each link, placed with the <visual><origin> of the M5 URDF
    they come from (see scripts/15_build_visual_model.py for why not the Pi one), then
    the gripper on the flange at the official mount from
    mycobot_280_pi_adaptive_gripper.urdf. The hulls are hidden, not removed."""
    for hull in spec.geoms:
        hull.group = HULL_GROUP
    for stem, entry in manifest["meshes"].items():
        if "link" in entry:
            _add_visual_mesh(spec, spec.body(entry["link"]), stem, VISUAL_DIR / f"{stem}.obj",
                             ROBOT_RGBA, pos=entry["origin_xyz"],
                             quat=rpy_to_quat(entry["origin_rpy"]))
    grip = manifest["gripper"]
    flange = spec.body(grip["parent_body"])
    _add_visual_mesh(spec, flange, "gripper", VISUAL_DIR / "gripper.obj", GRIPPER_RGBA,
                     pos=grip["mount_xyz"], quat=rpy_to_quat(grip["mount_rpy"]))
    # Tool point between the fingertips, for anyone who needs it (hidden group 4).
    flange.add_site(name="tcp", pos=grip["tcp_in_flange"], size=[0.004, 0, 0], group=4)


def _add_look(spec: mujoco.MjSpec) -> None:
    """Floor texture, sky, lights, shadows: presentation only, no effect on geometry."""
    spec.visual.global_.offwidth = 1920
    spec.visual.global_.offheight = 1080
    spec.visual.quality.shadowsize = 4096
    spec.visual.headlight.ambient = [0.35, 0.35, 0.35]
    spec.visual.headlight.diffuse = [0.45, 0.45, 0.45]

    spec.add_texture(name="sky", type=mujoco.mjtTexture.mjTEXTURE_SKYBOX,
                     builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT,
                     rgb1=[0.98, 0.98, 0.97], rgb2=[0.80, 0.82, 0.86], width=512, height=512)
    spec.add_texture(name="grid", type=mujoco.mjtTexture.mjTEXTURE_2D,
                     builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER,
                     rgb1=[0.86, 0.86, 0.84], rgb2=[0.78, 0.78, 0.76], width=512, height=512)
    floor_mat = spec.add_material(name="floor", texrepeat=[10, 10], reflectance=0.05)
    floor_mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "grid"

    spec.worldbody.add_light(pos=[0.4, -0.4, 1.2], dir=[-0.3, 0.3, -1.0],
                             diffuse=[0.6, 0.6, 0.6], castshadow=True)


def tube_mesh(points: np.ndarray, radius: float, sides: int = 8) -> tuple[np.ndarray, np.ndarray]:
    """A tube following a 3D polyline, as (vertices, triangle faces).

    Drawn as ONE mesh because every separate object costs ~2.8 ms per frame under
    WSL's D3D12 OpenGL layer: a 400-sphere trail took 1.1 s per frame, a tube adds
    almost nothing.
    """
    points = np.asarray(points, dtype=float)
    keep = np.r_[True, np.linalg.norm(np.diff(points, axis=0), axis=1) > 1e-5]
    points = points[keep]
    tangents = np.gradient(points, axis=0)
    tangents /= np.linalg.norm(tangents, axis=1, keepdims=True) + 1e-12
    angles = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    vertices = []
    normal = np.cross(tangents[0], [0.0, 0.0, 1.0])
    if np.linalg.norm(normal) < 1e-6:
        normal = np.cross(tangents[0], [1.0, 0.0, 0.0])
    for point, tangent in zip(points, tangents):
        # Carry the previous normal along the curve so the tube does not twist.
        normal = normal - np.dot(normal, tangent) * tangent
        normal /= np.linalg.norm(normal) + 1e-12
        binormal = np.cross(tangent, normal)
        for a in angles:
            vertices.append(point + radius * (np.cos(a) * normal + np.sin(a) * binormal))
    faces = []
    for i in range(len(points) - 1):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            c, d = a + sides, b + sides
            faces += [[a, b, d], [a, d, c]]
    return np.array(vertices), np.array(faces)


def build_world(scene: Scene | None = None, trail: np.ndarray | None = None,
                trail_rgba=(0.165, 0.471, 0.839, 0.45), visual: bool = True) -> mujoco.MjModel:
    """Robot + floor + the scene's boxes, as a compiled MuJoCo model.

    `visual` draws the full link meshes and gripper (robot/visual) instead of the
    hulls. Contacts come from the hulls either way. Falls back to the hulls if
    robot/visual has not been built.

    `trail` (N x 3 flange positions) adds the planned path as a translucent tube.
    It is visual only: contype/conaffinity 0, so it can never create a contact.
    """
    spec = mujoco.MjSpec.from_file(str(URDF))
    # MuJoCo turns discardvisual on for URDF input, which silently deletes every
    # material and texture at compile time (no floor texture, black sky). The URDF's
    # visual meshes are the same convex hulls as its collision meshes, so keeping them
    # changes nothing about geometry.
    spec.compiler.discardvisual = False
    _add_look(spec)

    for geom in spec.geoms:
        geom.rgba = ROBOT_RGBA
    manifest = _visual_manifest() if visual else None
    if manifest is not None:
        _add_visual_robot(spec, manifest)

    world = spec.worldbody
    world.add_geom(name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[1.0, 1.0, 0.01],
                   pos=[0.0, 0.0, FLOOR_TOP_Z], material="floor")
    if scene is not None:
        for i, box in enumerate(scene.objects):
            x, y, z, w = box.orientation            # scene JSON stores xyzw
            world.add_geom(name=f"obstacle{i}", type=mujoco.mjtGeom.mjGEOM_BOX,
                           size=[s / 2 for s in box.size], pos=box.position,
                           quat=[w, x, y, z],        # MuJoCo wants wxyz
                           rgba=OBSTACLE_RGBA)
    if trail is not None and len(trail) > 1:
        vertices, faces = tube_mesh(trail, radius=0.003)
        mesh = spec.add_mesh(name="trail", uservert=vertices.flatten().tolist(),
                             userface=faces.flatten().tolist())
        mesh.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL   # open tube, no volume
        world.add_geom(name="trail", type=mujoco.mjtGeom.mjGEOM_MESH, meshname="trail",
                       contype=0, conaffinity=0, rgba=list(trail_rgba))
    return spec.compile()


def set_config(model: mujoco.MjModel, data: mujoco.MjData, q) -> None:
    """Joint order matches PyBullet's (URDF order), so a logged config goes straight in."""
    data.qpos[: model.nq] = q
    mujoco.mj_forward(model, data)


def min_signed_distance(data: mujoco.MjData) -> float:
    """Smallest contact distance in the current state (negative = penetration).
    +inf when nothing is touching."""
    if data.ncon == 0:
        return float("inf")
    return float(min(data.contact[i].dist for i in range(data.ncon)))


def densify(path: list[list[float]], max_step: float) -> np.ndarray:
    """Linear interpolation in joint space so no joint moves more than max_step (rad)
    between consecutive rows. Used both for smooth video and the collision re-check."""
    points = [np.asarray(path[0], dtype=float)]
    for a, b in zip(path[:-1], path[1:]):
        a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
        n = max(1, int(np.ceil(np.max(np.abs(b - a)) / max_step)))
        points.extend(a + (b - a) * t for t in np.linspace(0, 1, n + 1)[1:])
    return np.array(points)


def recheck_path(model: mujoco.MjModel, path: list[list[float]],
                 step: float = 0.01) -> float:
    """Independent second-engine check: the minimum contact distance along the path
    (metres), interpolated every `step` rad. inf means nothing touched at all."""
    data = mujoco.MjData(model)
    worst = float("inf")
    for q in densify(path, step):
        set_config(model, data, q)
        worst = min(worst, min_signed_distance(data))
    return worst


def flange_trace(model: mujoco.MjModel, path_dense: np.ndarray) -> np.ndarray:
    """Cartesian positions of the flange along a densified path, for drawing."""
    data = mujoco.MjData(model)
    body = model.body(FLANGE_BODY).id
    trace = []
    for q in path_dense:
        set_config(model, data, q)
        trace.append(data.xpos[body].copy())
    return np.array(trace)
