"""Run: python scripts/25_real_arm_pose_check.py  (planner venv; needs data/real_arm/*.npz from 25a).
Sim-to-real sanity check: does our PyBullet collision model accept poses the real arm
actually reached? Every pose in the 21 Nov logs was physically reached (hand-guided teach or
replay), so a pose flagged as self- or floor-collision is a false positive of the model,
unless the gripper was touching the table while grasping."""
import sys
from pathlib import Path
import numpy as np
import pybullet as p
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.sim.robot import load_robot, set_config, in_collision
from src.sim.scene import add_floor

d = np.load(ROOT / "data/real_arm/joint_states_2026-11-21.npz")
q = d["q"]
uniq = np.unique(np.round(np.degrees(q), 1), axis=0)          # 0.1 deg grid
uniq = np.radians(uniq)
client = p.connect(p.DIRECT)
robot = load_robot(client, ROOT / "robot" / "mycobot_280_pi.urdf")
floor, floor_top = add_floor(client, robot)
lo, hi = np.array(robot.lower), np.array(robot.upper)
print("URDF joints:", robot.joint_names)
print("logged names:", list(d["names"]))
out_lim = ((uniq < lo - 1e-3) | (uniq > hi + 1e-3)).any(1)
print(f"{len(q)} joint states -> {len(uniq)} distinct poses (0.1 deg grid)")
print(f"outside URDF joint limits: {out_lim.sum()}")
print("observed range vs URDF limits (deg):")
for i, n in enumerate(robot.joint_names):
    print(f"  {n:24s} real {np.degrees(uniq[:, i].min()):7.1f} .. {np.degrees(uniq[:, i].max()):6.1f}"
          f"   urdf {np.degrees(lo[i]):7.1f} .. {np.degrees(hi[i]):6.1f}")
def classify(cfg):
    set_config(robot, cfg)
    if not in_collision(robot):
        return "free"
    p.performCollisionDetection(physicsClientId=client)
    pts = [c for c in p.getContactPoints(bodyA=robot.body_id, physicsClientId=client) if c[8] < 0]
    return "floor" if any(c[2] == floor for c in pts) else "self"
labels = np.array([classify(c) for c in uniq])
for k in ["free", "self", "floor"]:
    print(f"{k:6s}: {np.sum(labels == k):5d} ({100 * np.mean(labels == k):.1f}%)")
wl = [classify(w) for w in d["waypoints"]]
print("taught waypoints:", wl)
bad = uniq[labels != "free"]
if len(bad):
    print("example flagged poses (deg):", np.round(np.degrees(bad[:3]), 1).tolist())

import json
res = {"n_joint_states": int(len(q)), "n_distinct_poses": int(len(uniq)),
       "n_outside_limits": int(out_lim.sum()),
       "n_free": int(np.sum(labels == "free")), "n_self": int(np.sum(labels == "self")),
       "n_floor": int(np.sum(labels == "floor")),
       "n_waypoints": len(wl), "n_waypoints_free": wl.count("free"),
       "joint1_range_deg": [float(np.degrees(uniq[:, 0].min())), float(np.degrees(uniq[:, 0].max()))],
       "duration_min": float((d["t"].max() - d["t"].min()) / 60),
       "source": "SmolVLA project lab logs, 21 Nov 2026 (~/lab_logs/bags/lab_0912, lab_0914)"}
(ROOT / "results" / "real_arm").mkdir(parents=True, exist_ok=True)
(ROOT / "results" / "real_arm" / "pose_check.json").write_text(json.dumps(res, indent=1))
print("wrote results/real_arm/pose_check.json")
