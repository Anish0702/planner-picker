"""Run: python scripts/25_real_arm_pose_check.py  (planner venv; needs data/real_arm/*.npz from 25a/25b).
Sim-to-real sanity check: does our PyBullet collision model accept poses the real arm
actually reached? Two lab days:
  21 Nov 2026  hand-guided teaching and replay (ROS bags, exported by 25a)
  4 Dec 2026   vision pick-and-place: picks, towers, rows, a square (CSV logs, exported by 25b)
Every pose was physically reached, so a pose flagged as self- or floor-collision is a false
positive of the model, unless the tool was touching the table while grasping."""
import json
import sys
from pathlib import Path

import numpy as np
import pybullet as p

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.sim.robot import load_robot, set_config, in_collision
from src.sim.scene import add_floor

DAYS = {"2026-11-21": "hand-guided teaching and replay",
        "2026-12-04": "vision pick-and-place (picks, towers, rows, square)"}

client = p.connect(p.DIRECT)
robot = load_robot(client, ROOT / "robot" / "mycobot_280_pi.urdf")
floor, floor_top = add_floor(client, robot)
lo, hi = np.array(robot.lower), np.array(robot.upper)


def classify(cfg):
    set_config(robot, cfg)
    if not in_collision(robot):
        return "free"
    p.performCollisionDetection(physicsClientId=client)
    pts = [c for c in p.getContactPoints(bodyA=robot.body_id, physicsClientId=client) if c[8] < 0]
    return "floor" if any(c[2] == floor for c in pts) else "self"


def distinct(q):
    return np.radians(np.unique(np.round(np.degrees(q), 1), axis=0))   # 0.1 deg grid


per_day, all_q, minutes, n_states = {}, [], 0.0, 0
waypoints = []
for day, what in DAYS.items():
    d = np.load(ROOT / f"data/real_arm/joint_states_{day}.npz")
    q, t = d["q"], d["t"]
    if "session" in d:      # several sessions in one file: add up each session's length
        mins = sum((t[d["session"] == s].max() - t[d["session"] == s].min()) / 60
                   for s in np.unique(d["session"]))
    else:
        mins = (t.max() - t.min()) / 60
    if "waypoints" in d:
        waypoints += list(d["waypoints"])
    u = distinct(q)
    per_day[day] = {"what": what, "n_joint_states": int(len(q)), "n_distinct_poses": int(len(u)),
                    "minutes": round(float(mins), 1),
                    "joint1_range_deg": [round(float(np.degrees(u[:, 0].min())), 1),
                                         round(float(np.degrees(u[:, 0].max())), 1)]}
    all_q.append(q)
    minutes += mins
    n_states += len(q)
    print(day, per_day[day])

uniq = distinct(np.vstack(all_q))
out_lim = ((uniq < lo - 1e-3) | (uniq > hi + 1e-3)).any(1)
print(f"{n_states} joint states -> {len(uniq)} distinct poses (0.1 deg grid)")
print(f"outside URDF joint limits: {out_lim.sum()}")
for i, n in enumerate(robot.joint_names):
    print(f"  {n:24s} real {np.degrees(uniq[:, i].min()):7.1f} .. {np.degrees(uniq[:, i].max()):6.1f}"
          f"   urdf {np.degrees(lo[i]):7.1f} .. {np.degrees(hi[i]):6.1f}")
labels = np.array([classify(c) for c in uniq])
for k in ["free", "self", "floor"]:
    print(f"{k:6s}: {np.sum(labels == k):5d} ({100 * np.mean(labels == k):.1f}%)")
wl = [classify(w) for w in waypoints]
print("taught waypoints:", wl)
bad = uniq[labels != "free"]
if len(bad):
    print("example flagged poses (deg):", np.round(np.degrees(bad[:3]), 1).tolist())

res = {"n_joint_states": int(n_states), "n_distinct_poses": int(len(uniq)),
       "n_outside_limits": int(out_lim.sum()),
       "n_free": int(np.sum(labels == "free")), "n_self": int(np.sum(labels == "self")),
       "n_floor": int(np.sum(labels == "floor")),
       "n_waypoints": len(wl), "n_waypoints_free": wl.count("free"),
       "joint1_range_deg": [float(np.degrees(uniq[:, 0].min())), float(np.degrees(uniq[:, 0].max()))],
       "duration_min": float(minutes), "per_day": per_day,
       "source": "lab logs from the physical myCobot 280 Pi, 21 Nov and 4 Dec 2026"}
(ROOT / "results" / "real_arm").mkdir(parents=True, exist_ok=True)
(ROOT / "results" / "real_arm" / "pose_check.json").write_text(json.dumps(res, indent=1) + "\n")
print("wrote results/real_arm/pose_check.json")
