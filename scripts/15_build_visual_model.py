"""Build the render-only robot meshes (real link shapes + adaptive gripper) for MuJoCo replays.

Why a separate visual model
---------------------------
The planning URDF (robot/mycobot_280_pi.urdf) uses one convex hull per link. That is
right for collision checking but looks like a row of soap bars in videos, and it has
no gripper. This script converts the full upstream meshes into OBJ files that
src/viz/mujoco_world.py lays over the hulls at render time. Nothing here touches the
planning model: kinematics still come only from robot/mycobot_280_pi.urdf, and the
visual geoms never take part in contacts.

Sources (public elephantrobotics/mycobot_ros2, same clone script 01 uses):
  mycobot_280_m5/*.dae      arm links (the 280 Pi set is broken, see docs/DEV_NOTES.md;
                            the M5 is the same mechanical arm)
  mycobot_280_m5/mycobot_280_m5.urdf
                            where each M5 mesh sits inside its link (<visual><origin>)

Mesh placement comes from the URDF the mesh belongs to. The Pi URDF's visual origins
were written for the Pi meshes; for joint1 (90 deg yaw) and joint5 (different frame
altogether) they do not fit the M5 meshes, which is why joint5 looked detached from
the wrist in the old hull renders. Joint origins/axes (the kinematics) still come
only from robot/mycobot_280_pi.urdf.
  adaptive_gripper/*.dae    gripper body and the six finger links
  mycobot_280_pi/mycobot_280_pi_adaptive_gripper.urdf
                            the official flange -> gripper mount, and where each
                            finger link sits

Unit fix: G_base.dae and every gripper .dae declare <unit meter="0.001"> (they are in
millimetres). trimesh ignores that tag, so we read it ourselves and scale.

Meshes are decimated to at most MAX_FACES faces. This is fine for rendering only;
the collision hulls are never decimated (see docs/DEV_NOTES.md "Do not decimate the hulls").

Run (WSL):  python scripts/15_build_visual_model.py
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import trimesh
from trimesh.transformations import euler_matrix

REPO_ROOT = Path(__file__).resolve().parent.parent
MYCOBOT_ROOT = Path.home() / "src/mycobot_ros2/mycobot_description/urdf"
OUT_DIR = REPO_ROOT / "robot" / "visual"

ARM_MESHES = ["G_base", "joint1", "joint2", "joint3", "joint4", "joint5", "joint6", "joint7"]
FINGER_LINKS = ["gripper_left1", "gripper_left2", "gripper_left3",
                "gripper_right1", "gripper_right2", "gripper_right3"]
MOUNT_JOINT = "joint6output_to_gripper_base"
MAX_FACES = 12000


def collada_unit(path: Path) -> float:
    """Metres per file unit, from the COLLADA <unit meter=...> tag (1.0 if absent)."""
    match = re.search(r'<unit[^>]*meter="([0-9.eE+-]+)"', path.read_text(errors="ignore"))
    return float(match.group(1)) if match else 1.0


def decimate(mesh: trimesh.Trimesh, max_faces: int = MAX_FACES) -> trimesh.Trimesh:
    if len(mesh.faces) > max_faces:
        mesh = mesh.simplify_quadric_decimation(face_count=max_faces)
    return mesh


def write_obj(mesh: trimesh.Trimesh, path: Path) -> None:
    """Geometry + normals only. Colour is set in MuJoCo, so no .mtl or texture files."""
    path.write_text(trimesh.exchange.obj.export_obj(
        mesh, include_normals=True, include_color=False, include_texture=False))


def load_dae(path: Path) -> trimesh.Trimesh:
    """One clean triangle mesh in metres, in the file's own frame."""
    mesh = trimesh.load(path, force="mesh")
    mesh = trimesh.Trimesh(mesh.vertices, mesh.faces)   # drop materials and UVs
    mesh.apply_scale(collada_unit(path))
    mesh.merge_vertices()
    mesh.update_faces(mesh.unique_faces())      # G_base.dae stores its geometry twice
    mesh.remove_unreferenced_vertices()
    mesh = decimate(mesh)
    largest = float(max(mesh.extents))
    if not 0.005 <= largest <= 0.40:
        raise ValueError(f"{path.name}: extent {largest:.3f} m is not a plausible link size")
    return mesh


def origin_matrix(element) -> np.ndarray:
    """4x4 transform from a URDF <origin xyz rpy> element (identity if missing)."""
    matrix = np.eye(4)
    if element is None:
        return matrix
    rpy = [float(v) for v in element.get("rpy", "0 0 0").split()]
    matrix = euler_matrix(*rpy, axes="sxyz")       # URDF rpy = fixed-axis roll, pitch, yaw
    matrix[:3, 3] = [float(v) for v in element.get("xyz", "0 0 0").split()]
    return matrix


def link_visual_origins(urdf: Path) -> dict[str, dict]:
    """Mesh stem -> {link, xyz, rpy} of its <visual><origin> in an upstream URDF."""
    origins = {}
    for link in ET.parse(urdf).getroot().findall("link"):
        mesh, origin = link.find("visual/geometry/mesh"), link.find("visual/origin")
        if mesh is None:
            continue
        origins[Path(mesh.get("filename")).stem] = {
            "link": link.get("name"),
            "xyz": [float(v) for v in origin.get("xyz", "0 0 0").split()],
            "rpy": [float(v) for v in origin.get("rpy", "0 0 0").split()]}
    return origins


def gripper_layout(urdf: Path) -> tuple[dict, dict]:
    """From the official Pi+gripper URDF: the mount joint origin, and for every gripper
    link the transform gripper_base -> mesh frame with all finger joints at 0."""
    root = ET.parse(urdf).getroot()
    joints = {j.get("name"): j for j in root.findall("joint")}
    mount = joints[MOUNT_JOINT].find("origin")
    mount_spec = {"xyz": [float(v) for v in mount.get("xyz").split()],
                  "rpy": [float(v) for v in mount.get("rpy").split()]}

    parent_of = {j.find("child").get("link"): j for j in joints.values()}
    placements = {}
    for link in root.findall("link"):
        name = link.get("name")
        if not name.startswith("gripper_"):
            continue
        chain, current = np.eye(4), name
        while current != "gripper_base":           # walk up to gripper_base
            joint = parent_of[current]
            chain = origin_matrix(joint.find("origin")) @ chain
            current = joint.find("parent").get("link")
        placements[name] = chain @ origin_matrix(link.find("visual/origin"))
    return mount_spec, placements


def tcp_point(fingers: dict[str, trimesh.Trimesh]) -> tuple[list[float], list[float]]:
    """A tool point between the two fingertips, in the gripper_base frame.

    The fingers extend along gripper +y. Fingertip = the far end of the outer finger
    links (left1/right1). TCP = midway between the two fingers, 10 mm back from the
    tip (roughly the middle of the finger pads), at the fingers' mid-height in z."""
    left, right = fingers["gripper_left1"], fingers["gripper_right1"]
    tip_y = min(left.bounds[1][1], right.bounds[1][1])
    mid_z = (left.bounds[0][2] + left.bounds[1][2]) / 2
    mid_x = (left.bounds[1][0] + right.bounds[0][0]) / 2   # left is -x, right is +x
    tip = [mid_x, tip_y, mid_z]
    return [mid_x, tip_y - 0.010, mid_z], tip


def source_commit(root: Path) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src", type=Path, default=MYCOBOT_ROOT,
                        help="mycobot_description/urdf folder of a mycobot_ros2 clone")
    parser.add_argument("--dest", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    args.dest.mkdir(parents=True, exist_ok=True)
    manifest = {"source": "elephantrobotics/mycobot_ros2 (public)",
                "source_commit": source_commit(args.src), "max_faces": MAX_FACES,
                "meshes": {}}

    origins = link_visual_origins(args.src / "mycobot_280_m5" / "mycobot_280_m5.urdf")
    for stem in ARM_MESHES:
        source = args.src / "mycobot_280_m5" / f"{stem}.dae"
        mesh = load_dae(source)
        write_obj(mesh, args.dest / f"{stem}.obj")
        manifest["meshes"][stem] = {"from": f"mycobot_280_m5/{stem}.dae",
                                    "unit_m": collada_unit(source), "faces": len(mesh.faces),
                                    "link": origins[stem]["link"],
                                    "origin_xyz": origins[stem]["xyz"],
                                    "origin_rpy": origins[stem]["rpy"]}
        print(f"  {stem:<14} {len(mesh.faces):>6} faces  unit {collada_unit(source):g} m")

    urdf = args.src / "mycobot_280_pi" / "mycobot_280_pi_adaptive_gripper.urdf"
    mount, placements = gripper_layout(urdf)
    parts, fingers = [], {}
    for name in ["gripper_base"] + FINGER_LINKS:
        part = load_dae(args.src / "adaptive_gripper" / f"{name}.dae")
        part.apply_transform(placements[name])
        parts.append(part)
        fingers[name] = part
    gripper = decimate(trimesh.util.concatenate(parts), 2 * MAX_FACES)
    write_obj(gripper, args.dest / "gripper.obj")
    tcp, tip = tcp_point(fingers)
    manifest["meshes"]["gripper"] = {"from": "adaptive_gripper/*.dae (7 links, fingers at 0)",
                                     "unit_m": 0.001, "faces": len(gripper.faces)}

    mount_matrix = origin_matrix(ET.Element("origin", xyz=" ".join(map(str, mount["xyz"])),
                                            rpy=" ".join(map(str, mount["rpy"]))))
    tcp_flange = (mount_matrix @ np.r_[tcp, 1.0])[:3]
    manifest["gripper"] = {
        "parent_body": "joint6_flange",
        "mount_from": f"mycobot_280_pi/{urdf.name} joint {MOUNT_JOINT}",
        "mount_xyz": mount["xyz"], "mount_rpy": mount["rpy"],
        "tcp_in_gripper_base": [round(v, 5) for v in tcp],
        "fingertip_in_gripper_base": [round(v, 5) for v in tip],
        "tcp_in_flange": [round(float(v), 5) for v in tcp_flange],
    }
    (args.dest / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"  gripper        {len(gripper.faces):>6} faces  mount {mount}")
    print(f"  TCP in flange frame: {np.round(tcp_flange, 4).tolist()} m")
    print(f"wrote {args.dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
