"""Build a PyBullet-loadable myCobot 280 Pi URDF with convex-hull collision geometry.

Why this script is more than a file copy
---------------------------------------
The upstream 280 Pi mesh set is partly broken. Checked 2026-09-16 against
elephantrobotics/mycobot_ros2 @ depth-1 clone:

  G_base.dae, joint1_pi.dae, joint6.dae, joint7.dae   bounding boxes of tens of metres
                                                      (unit scale never applied)
  joint5.dae                                          corrupt: broken material reference
  joint2/3/4.dae                                       fine

PyBullet silently skips meshes it cannot parse, so loading the raw Pi URDF gives you a
robot with invisible links and a collision checker that quietly returns wrong answers.

The 280 M5 is the same mechanical arm with a different controller, and its mesh set is
clean: every link loads, all correctly scaled in metres. So link geometry comes from
the M5 folder while all kinematics — joint origins, axes, limits — stay exactly as the
Pi URDF defines them. Only the <mesh filename> values change.

Each mesh is then reduced to its convex hull. Hulls are what MoveIt and most planning
stacks use for collision: an order of magnitude faster to check, and conservative (a
hull is never smaller than the true link, so it never misses a real collision). The
tradeoff is that a few near-touching configurations get called invalid.

Gripper planning model (--gripper)
----------------------------------
Also writes robot/mycobot_280_pi_gripper.urdf: the arm URDF above, unchanged, plus the
official adaptive gripper as FIXED links at one finger opening (the one whose pads are
25 mm apart, so it holds every v2 object). The arm stays 6-DOF. Sources (public
mycobot_ros2): mycobot_280_pi/mycobot_280_pi_adaptive_gripper.urdf for the mount and the
finger linkage, adaptive_gripper/*.dae for the shapes (those files are in millimetres;
trimesh ignores the COLLADA unit tag, so we apply it ourselves). Collision = 3 convex
hulls: palm, left finger (left1+2+3), right finger, stored in robot/meshes_gripper/. A
massless `tcp` link sits between the finger pads. Numbers go to
robot/meshes_gripper/gripper.json.

Run:  python scripts/01_prepare_urdf.py              (arm only, as before)
      python scripts/01_prepare_urdf.py --gripper    (arm, then the gripper URDF)
      python scripts/01_prepare_urdf.py --gripper-only   (gripper URDF from the existing arm URDF)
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
from trimesh.transformations import euler_matrix, rotation_matrix

REPO_ROOT = Path(__file__).resolve().parent.parent
MYCOBOT_ROOT = Path.home() / "src/mycobot_ros2/mycobot_description/urdf"

# What the Pi URDF asks for -> which M5 file actually holds that geometry.
# The base housing and link 1 differ between variants because the controller box
# differs; the rest of the arm is mechanically identical.
MESH_SUBSTITUTIONS = {
    "G_base.dae": "G_base.dae",
    "joint1_pi.dae": "joint1.dae",
    "joint2.dae": "joint2.dae",
    "joint3.dae": "joint3.dae",
    "joint4.dae": "joint4.dae",
    "joint5.dae": "joint5.dae",
    "joint6.dae": "joint6.dae",
    "joint7.dae": "joint7.dae",
}

MESH_REF = re.compile(r'filename\s*=\s*"package://[^"]*/([^"/]+)"')

# A myCobot link is a few centimetres. Anything far outside this range means the
# source mesh has a unit problem and must not be trusted.
MIN_EXTENT_M = 0.005
MAX_EXTENT_M = 0.40


def build_hull(source: Path, dest: Path) -> tuple[int, float, bool]:
    """Convex-hull one mesh and write it as OBJ.

    Some meshes in this repo store coordinates in millimetres while the URDF assumes
    metres, which makes a 150 mm base plate come out as a 150 m slab. The factor is
    exactly 1000, so it is safe to detect and correct — but only when the corrected
    size lands in the plausible range for a link on a 280 mm-reach arm. Anything else
    is a real defect and gets raised rather than guessed at.

    Returns (face count, largest extent in metres, whether a unit fix was applied).
    """
    mesh = trimesh.load(source, force="mesh")
    if len(mesh.vertices) == 0:
        raise ValueError("mesh has no vertices")

    hull = mesh.convex_hull
    largest = float(max(hull.extents))
    rescaled = False

    if largest > MAX_EXTENT_M and MIN_EXTENT_M <= largest / 1000.0 <= MAX_EXTENT_M:
        hull.apply_scale(1.0 / 1000.0)
        largest = float(max(hull.extents))
        rescaled = True

    if not (MIN_EXTENT_M <= largest <= MAX_EXTENT_M):
        raise ValueError(
            f"extent {largest:.3f} m is outside the plausible range for a myCobot link, "
            f"and is not a clean millimetre/metre mismatch"
        )

    hull.export(dest)
    return len(hull.faces), largest, rescaled


def mesh_origins(urdf_text: str) -> dict[str, str]:
    """Each link's visual <origin .../> tag, by link name."""
    out = {}
    for name, body in re.findall(r'<link name="([^"]+)">(.*?)</link>', urdf_text, re.S):
        visual = re.search(r"<visual>.*?(<origin[^>]*/>)", body, re.S)
        if visual:
            out[name] = visual.group(1)
    return out


def use_mesh_origins(text: str, source_text: str) -> str:
    """Place each mesh with the origin from the URDF the mesh came from.

    The meshes are the M5's, and for joint1 and joint5 the M5 URDF places them
    differently from the Pi URDF (joint5: about 39 mm apart; joint1: turned 90 deg).
    Keeping the Pi origins put the joint5 hull beside the real link, leaving part of
    the wrist without collision geometry (found 20 Oct 2026). Joint frames still come
    from the Pi URDF; they differ from the M5's by at most 1 mm except joint2, which
    sits 8 mm higher on the Pi (its taller turret, so the M5 joint1 mesh is 8 mm short).
    """
    wanted = mesh_origins(source_text)

    def fix(match: re.Match) -> str:
        name, body = match.group(1), match.group(2)
        if name in wanted:
            # The origin tag anywhere inside each <visual> / <collision> element.
            body = re.sub(r"(<(visual|collision)>(?:(?!</\2>).)*?)<origin[^>]*/>",
                          lambda m: m.group(1) + wanted[name], body, flags=re.S)
        return f'<link name="{name}">{body}</link>'

    return re.sub(r'<link name="([^"]+)">(.*?)</link>', fix, text, flags=re.S)


def rewrite_urdf(text: str, mesh_source_text: str | None = None) -> str:
    """Point every mesh at its local hull, and strip what PyBullet cannot parse."""
    def to_hull(match: re.Match) -> str:
        original = match.group(1)
        stem = Path(MESH_SUBSTITUTIONS.get(original, original)).stem
        return f'filename="meshes/{stem}.obj"'

    text = MESH_REF.sub(to_hull, text)
    if mesh_source_text is not None:
        text = use_mesh_origins(text, mesh_source_text)

    # PyBullet's URDF parser does not understand the xacro namespace, and the one
    # xacro property in this file is never used.
    text = re.sub(r'\s*xmlns:xacro="[^"]*"', "", text)
    text = re.sub(r"<xacro:[^>]*/>\s*", "", text)
    text = text.replace('<?xml version="1.1"?>', '<?xml version="1.0"?>')
    return add_inertials(text)


# Placeholder mass properties. Nothing in this project simulates dynamics: PyBullet
# only teleports joints for collision checks, and MuJoCo only replays logged paths.
# Without an <inertial> tag PyBullet prints two warning lines per link on every load,
# which floods every log. Values are nominal (100 g, small box-like inertia).
INERTIAL = """
    <inertial>
      <mass value="0.1"/>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <inertia ixx="1e-4" ixy="0" ixz="0" iyy="1e-4" iyz="0" izz="1e-4"/>
    </inertial>"""


def add_inertials(text: str) -> str:
    """Give every <link> without an <inertial> the placeholder one. Idempotent."""
    def add(match: re.Match) -> str:
        opening, body = match.group(1), match.group(2)
        if "<inertial>" in body:
            return match.group(0)
        return f"{opening}{INERTIAL}{body}</link>"

    return re.sub(r'(<link name="[^"]+"\s*>)(.*?)</link>', add, text, flags=re.S)


# ---------------------------------------------------------------------------------------
# Gripper planning model
# ---------------------------------------------------------------------------------------

GRIPPER_URDF_NAME = "mycobot_280_pi_gripper.urdf"
GRIPPER_MESH_DIR = "meshes_gripper"
MOUNT_JOINT = "joint6output_to_gripper_base"
OPENING_JOINT = "gripper_controller"
# Every v2 object is grasped across its 25 mm side, so one opening serves all problems.
HOLD_WIDTH_M = 0.025
# The pad = the last 10 mm of each outer finger link (left1/right1); the TCP sits in the
# middle of it. Same definition as the render model (scripts/15_build_visual_model.py).
PAD_LENGTH_M = 0.010
# Hull name -> upstream links whose meshes it covers, at the holding opening.
GRIPPER_HULLS = {
    "gripper_base": ["gripper_base"],
    "gripper_left": ["gripper_left1", "gripper_left2", "gripper_left3"],
    "gripper_right": ["gripper_right1", "gripper_right2", "gripper_right3"],
}
# tcp frame: z = approach (out of the fingers, gripper_base +y), x = finger closing axis
# (gripper_base +x). That is gripper_base turned -90 deg about x.
TCP_RPY = (-1.5708, 0.0, 0.0)


def collada_unit(path: Path) -> float:
    """Metres per file unit, from the COLLADA <unit meter=...> tag (1.0 if absent)."""
    match = re.search(r'<unit[^>]*meter="([0-9.eE+-]+)"', path.read_text(errors="ignore"))
    return float(match.group(1)) if match else 1.0


def load_dae_m(path: Path) -> trimesh.Trimesh:
    """A mesh in metres in its own file frame (the gripper .dae files are millimetres)."""
    mesh = trimesh.load(path, force="mesh")
    mesh = trimesh.Trimesh(np.asarray(mesh.vertices) * collada_unit(path), mesh.faces)
    if len(mesh.vertices) == 0:
        raise ValueError(f"{path.name}: mesh has no vertices")
    return mesh


def origin_matrix(element) -> np.ndarray:
    """4x4 transform of a URDF <origin xyz rpy> element (identity if missing)."""
    if element is None:
        return np.eye(4)
    rpy = [float(v) for v in element.get("rpy", "0 0 0").split()]
    matrix = euler_matrix(*rpy, axes="sxyz")       # URDF rpy = fixed-axis roll, pitch, yaw
    matrix[:3, 3] = [float(v) for v in element.get("xyz", "0 0 0").split()]
    return matrix


def gripper_placements(gripper_urdf: Path, opening: float) -> tuple[dict, dict]:
    """gripper_base -> mesh frame of every gripper link, with the finger joints at `opening`.

    The fingers are a parallel linkage: every finger joint mimics `gripper_controller`
    (multiplier +-1), so one number sets the whole hand. Returns (placements, mount origin).
    """
    root = ET.parse(gripper_urdf).getroot()
    joints = {j.get("name"): j for j in root.findall("joint")}
    parent_joint = {j.find("child").get("link"): j for j in joints.values()}

    def joint_value(joint) -> float:
        if joint.get("type") == "fixed":
            return 0.0
        if joint.get("name") == OPENING_JOINT:
            return opening
        mimic = joint.find("mimic")
        if mimic is None or mimic.get("joint") != OPENING_JOINT:
            raise ValueError(f"unexpected free gripper joint {joint.get('name')}")
        return float(mimic.get("multiplier", "1")) * opening + float(mimic.get("offset", "0"))

    placements = {}
    for link in root.findall("link"):
        name = link.get("name")
        if not name.startswith("gripper_"):
            continue
        chain, current = np.eye(4), name
        while current != "gripper_base":
            joint = parent_joint[current]
            axis = [float(v) for v in joint.find("axis").get("xyz").split()] \
                if joint.find("axis") is not None else [0, 0, 1]
            motion = rotation_matrix(joint_value(joint), axis)
            chain = origin_matrix(joint.find("origin")) @ motion @ chain
            current = joint.find("parent").get("link")
        placements[name] = chain @ origin_matrix(link.find("visual/origin"))

    mount = joints[MOUNT_JOINT].find("origin")
    mount_spec = {"xyz": [float(v) for v in mount.get("xyz").split()],
                  "rpy": [float(v) for v in mount.get("rpy").split()]}
    return placements, mount_spec


def gripper_limits(gripper_urdf: Path) -> tuple[float, float]:
    limit = {j.get("name"): j for j in ET.parse(gripper_urdf).getroot().findall("joint")}[
        OPENING_JOINT].find("limit")
    return float(limit.get("lower")), float(limit.get("upper"))


def placed_links(meshes: dict[str, trimesh.Trimesh], placements: dict) -> dict:
    out = {}
    for name, mesh in meshes.items():
        moved = mesh.copy()
        moved.apply_transform(placements[name])
        out[name] = moved
    return out


def pad_gap(placed: dict) -> float:
    """Distance between the inner faces of the two finger pads (gripper_base x axis).
    Left finger is on -x, right on +x."""
    def pad(mesh):
        v = mesh.vertices
        return v[v[:, 1] >= v[:, 1].max() - PAD_LENGTH_M]
    left, right = pad(placed["gripper_left1"]), pad(placed["gripper_right1"])
    return float(right[:, 0].min() - left[:, 0].max())


def tcp_point(placed: dict) -> np.ndarray:
    """Middle of the pads, in the gripper_base frame: midway between the inner pad faces
    in x, 10 mm back from the shorter fingertip in y (as in the render model), and at
    the finger's mid-height in z."""
    left, right = placed["gripper_left1"], placed["gripper_right1"]
    lv, rv = left.vertices, right.vertices
    tip_y = min(lv[:, 1].max(), rv[:, 1].max())
    left_pad = lv[lv[:, 1] >= lv[:, 1].max() - PAD_LENGTH_M]
    right_pad = rv[rv[:, 1] >= rv[:, 1].max() - PAD_LENGTH_M]
    mid_x = (left_pad[:, 0].max() + right_pad[:, 0].min()) / 2
    mid_z = (left.bounds[0][2] + left.bounds[1][2]) / 2
    return np.array([mid_x, tip_y - PAD_LENGTH_M, mid_z])


def holding_opening(meshes: dict, gripper_urdf: Path, width: float = HOLD_WIDTH_M) -> float:
    """The gripper_controller value whose pads are `width` apart, by bisection.

    Upstream limits are -0.74 .. 0.15. The pad gap shrinks as the value goes down
    (negative = closing), which is checked here rather than assumed."""
    low, high = gripper_limits(gripper_urdf)

    def gap(q):
        return pad_gap(placed_links(meshes, gripper_placements(gripper_urdf, q)[0]))

    if not gap(low) < width < gap(high):
        raise ValueError(f"pad gap {gap(low)*1000:.1f}..{gap(high)*1000:.1f} mm "
                         f"does not bracket {width*1000:.1f} mm")
    for _ in range(50):
        mid = (low + high) / 2
        low, high = (mid, high) if gap(mid) < width else (low, mid)
    return (low + high) / 2


def check_extent(mesh: trimesh.Trimesh, name: str) -> float:
    largest = float(max(mesh.extents))
    if not (MIN_EXTENT_M <= largest <= MAX_EXTENT_M):
        raise ValueError(f"{name}: extent {largest:.3f} m is not plausible for a gripper part")
    return largest


def gripper_urdf_text(arm_text: str, mount: dict, tcp: np.ndarray) -> str:
    """The arm URDF with the gripper appended as fixed links (arm joints untouched)."""
    def fmt(values):
        return " ".join(f"{v:.6g}" for v in values)

    def mesh_link(name: str) -> str:
        geometry = (f'<geometry><mesh filename="{GRIPPER_MESH_DIR}/{name}.obj"/></geometry>'
                    f'<origin xyz="0 0 0" rpy="0 0 0"/>')
        return (f'  <link name="{name}">{INERTIAL}\n'
                f'    <visual>{geometry}</visual>\n'
                f'    <collision>{geometry}</collision>\n  </link>\n')

    def fixed(name, parent, child, xyz=(0, 0, 0), rpy=(0, 0, 0)) -> str:
        return (f'  <joint name="{name}" type="fixed">\n'
                f'    <parent link="{parent}"/>\n    <child link="{child}"/>\n'
                f'    <origin xyz="{fmt(xyz)}" rpy="{fmt(rpy)}"/>\n  </joint>\n')

    # Massless, no geometry: only a frame for IK targets and for the held object.
    tcp_link = ('  <link name="tcp">\n    <inertial>\n      <mass value="0"/>\n'
                '      <origin xyz="0 0 0" rpy="0 0 0"/>\n'
                '      <inertia ixx="0" ixy="0" ixz="0" iyy="0" iyz="0" izz="0"/>\n'
                '    </inertial>\n  </link>\n')
    block = ("\n  <!-- adaptive gripper, fixed at the 25 mm holding opening "
             "(scripts/01_prepare_urdf.py --gripper) -->\n"
             + fixed(MOUNT_JOINT, "joint6_flange", "gripper_base", mount["xyz"], mount["rpy"])
             + mesh_link("gripper_base")
             + fixed("gripper_base_to_gripper_left", "gripper_base", "gripper_left")
             + mesh_link("gripper_left")
             + fixed("gripper_base_to_gripper_right", "gripper_base", "gripper_right")
             + mesh_link("gripper_right")
             + fixed("gripper_base_to_tcp", "gripper_base", "tcp", tcp, TCP_RPY)
             + tcp_link)
    if arm_text.count("</robot>") != 1:
        raise ValueError("arm URDF must end with exactly one </robot>")
    return arm_text.replace("</robot>", block + "</robot>")


def source_commit(root: Path) -> str:
    """Commit of the mycobot_ros2 clone the meshes came from."""
    try:
        return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        pass
    # No usable git (e.g. the clone read over a network path): read .git by hand.
    for folder in [root, *root.parents]:
        git = folder / ".git"
        if not (git / "HEAD").is_file():
            continue
        head = (git / "HEAD").read_text().strip()
        if not head.startswith("ref: "):
            return head
        ref = git / head[5:]
        return ref.read_text().strip() if ref.is_file() else "unknown"
    return "unknown"


def build_gripper(src_root: Path, dest: Path) -> int:
    """Write robot/meshes_gripper/*.obj, gripper.json and robot/mycobot_280_pi_gripper.urdf."""
    gripper_urdf = src_root / "mycobot_280_pi" / "mycobot_280_pi_adaptive_gripper.urdf"
    arm_urdf = dest / "mycobot_280_pi.urdf"
    for needed in (gripper_urdf, arm_urdf):
        if not needed.is_file():
            print(f"ERROR: {needed} not found.")
            return 1

    names = [n for links in GRIPPER_HULLS.values() for n in links]
    meshes = {n: load_dae_m(src_root / "adaptive_gripper" / f"{n}.dae") for n in names}

    q_hold = holding_opening(meshes, gripper_urdf)
    low, high = gripper_limits(gripper_urdf)
    placements, mount = gripper_placements(gripper_urdf, q_hold)
    placed = placed_links(meshes, placements)
    gaps = {f"{q:+.2f}": pad_gap(placed_links(meshes, gripper_placements(gripper_urdf, q)[0]))
            for q in (low, 0.0, high)}
    tcp = tcp_point(placed)

    mesh_out = dest / GRIPPER_MESH_DIR
    mesh_out.mkdir(parents=True, exist_ok=True)
    hulls = {}
    print(f"gripper from    : {gripper_urdf.parent.parent.name}/adaptive_gripper")
    for hull_name, links in GRIPPER_HULLS.items():
        hull = trimesh.util.concatenate([placed[n] for n in links]).convex_hull
        extent = check_extent(hull, hull_name)       # no decimation, see docs/DEV_NOTES.md
        hull.export(mesh_out / f"{hull_name}.obj")
        hulls[hull_name] = {"links": links, "faces": len(hull.faces),
                            "extent_m": round(extent, 5),
                            "volume_cm3": round(float(hull.volume) * 1e6, 3)}
        print(f"  {hull_name:<14} <- {'+'.join(links):<44} {len(hull.faces):>4} faces, "
              f"{extent * 1000:>4.0f} mm")

    mount_matrix = origin_matrix(ET.Element("origin", xyz=" ".join(map(str, mount["xyz"])),
                                            rpy=" ".join(map(str, mount["rpy"]))))
    tcp_flange = (mount_matrix @ np.r_[tcp, 1.0])[:3]
    info = {
        "source": "elephantrobotics/mycobot_ros2 (public)",
        "source_commit": source_commit(src_root),
        "mount_parent": "joint6_flange", "mount_xyz": mount["xyz"], "mount_rpy": mount["rpy"],
        "opening_joint": OPENING_JOINT, "opening_limits": [low, high],
        "closing_direction": "negative" if gaps[f"{low:+.2f}"] < gaps[f"{high:+.2f}"]
                             else "positive",
        "hold_width_m": HOLD_WIDTH_M, "hold_opening": round(q_hold, 6),
        "pad_gap_m_at": {k: round(v, 5) for k, v in gaps.items()},
        "pad_gap_m_hold": round(pad_gap(placed), 6),
        "tcp_in_gripper_base": [round(float(v), 6) for v in tcp],
        "tcp_rpy_in_gripper_base": list(TCP_RPY),
        "tcp_in_flange": [round(float(v), 6) for v in tcp_flange],
        "hulls": hulls,
    }
    (mesh_out / "gripper.json").write_text(json.dumps(info, indent=2) + "\n")

    out = dest / GRIPPER_URDF_NAME
    out.write_text(gripper_urdf_text(arm_urdf.read_text(encoding="utf-8"), mount, tcp),
                   encoding="utf-8")
    print(f"\nopening {OPENING_JOINT} = {q_hold:+.4f} rad -> pad gap "
          f"{pad_gap(placed) * 1000:.2f} mm  (limits {low}..{high}; "
          f"gap {gaps[f'{low:+.2f}'] * 1000:.1f} mm at {low}, "
          f"{gaps[f'{high:+.2f}'] * 1000:.1f} mm at {high})")
    print(f"TCP in flange frame: {np.round(tcp_flange * 1000, 2).tolist()} mm")
    print(f"URDF   -> {out}\nmeshes -> {mesh_out}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pi-dir", type=Path, default=MYCOBOT_ROOT / "mycobot_280_pi",
                        help="source of the kinematics (the URDF itself)")
    parser.add_argument("--mesh-dir", type=Path, default=MYCOBOT_ROOT / "mycobot_280_m5",
                        help="source of the link geometry")
    parser.add_argument("--dest", type=Path, default=REPO_ROOT / "robot")
    parser.add_argument("--gripper", action="store_true",
                        help="also write the gripper planning URDF")
    parser.add_argument("--gripper-only", action="store_true",
                        help="write only the gripper URDF, from the existing arm URDF in --dest")
    args = parser.parse_args()

    if args.gripper_only:
        return build_gripper(args.pi_dir.parent, args.dest)
    status = build_arm(args)
    if status == 0 and args.gripper:
        print()
        status = build_gripper(args.pi_dir.parent, args.dest)
    return status


def build_arm(args) -> int:
    source_urdf = args.pi_dir / "mycobot_280_pi.urdf"
    if not source_urdf.is_file():
        print(f"ERROR: {source_urdf} not found.")
        print("  git clone --depth 1 https://github.com/elephantrobotics/mycobot_ros2.git")
        return 1

    mesh_out = args.dest / "meshes"
    mesh_out.mkdir(parents=True, exist_ok=True)

    # Clear stale .dae copies from an earlier run so nothing half-converted lingers.
    for old in mesh_out.glob("*.dae"):
        old.unlink()

    print(f"kinematics from : {args.pi_dir.name}")
    print(f"geometry from   : {args.mesh_dir.name}\n")

    failures = []
    for wanted, substitute in MESH_SUBSTITUTIONS.items():
        source = args.mesh_dir / substitute
        dest = mesh_out / f"{Path(substitute).stem}.obj"
        try:
            faces, extent, rescaled = build_hull(source, dest)
            notes = []
            if wanted != substitute:
                notes.append(f"was {wanted}")
            if rescaled:
                notes.append("mm->m fixed")
            suffix = f"  ({', '.join(notes)})" if notes else ""
            print(f"  {substitute:<14} -> {dest.name:<14} {faces:>4} faces, "
                  f"{extent * 1000:>5.0f} mm{suffix}")
        except Exception as exc:
            failures.append(f"{substitute}: {exc}")
            print(f"  {substitute:<14} FAILED: {exc}")

    if failures:
        print(f"\n{len(failures)} mesh(es) failed. Not writing the URDF.")
        return 1

    dest_urdf = args.dest / "mycobot_280_pi.urdf"
    mesh_urdf = args.mesh_dir / f"{args.mesh_dir.name}.urdf"
    dest_urdf.write_text(rewrite_urdf(source_urdf.read_text(encoding="utf-8"),
                                      mesh_urdf.read_text(encoding="utf-8")),
                         encoding="utf-8")

    total_kb = sum(f.stat().st_size for f in mesh_out.glob("*.obj")) / 1024
    print(f"\nURDF   -> {dest_urdf}")
    print(f"meshes -> {mesh_out}  ({len(MESH_SUBSTITUTIONS)} hulls, {total_kb:.0f} KB)")
    print("\nNext: python scripts/02_load_robot.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
