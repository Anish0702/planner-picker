"""Run our decision rule's first step on moves the real arm actually made.

Every place where the real arm stood still for at least 0.5 s (21 Nov and 4 Dec lab logs) is a
stop. Each pair of consecutive stops in one session is a real move: a start and a goal the arm
really travelled between. Such a move is solvable by definition, so the rule must not give up
on it. For each move we
  1. try RRTConnect for 0.5 s (the probe), as the rule does,
  2. compute the cheap features, including the base-sweep test, and time them.
The scene is the arm and the table only: the small blocks of the 4 Dec session are not in our
scene format. So these are easy moves, and the check says only that the probe and the
base-sweep test behave sensibly on real start and goal poses.

Run (planner venv):  OMP_NUM_THREADS=1 python scripts/27_real_moves_probe.py
Writes results/real_arm/real_moves.json
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402
import pybullet as p  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.features.cheap import problem_features  # noqa: E402
from src.planning.ompl_runner import quiet_ompl, solve  # noqa: E402
from src.sim.robot import is_valid, load_robot  # noqa: E402
from src.sim.scene import add_floor  # noqa: E402

PROBE_S = 0.5
STILL_RAD = np.radians(1.5)      # joints within 1.5 deg count as standing still
STILL_S = 0.5                    # for at least this long
NEW_STOP_RAD = np.radians(5.0)   # a stop must differ from the previous one by 5 deg somewhere
GAP_S = 60.0                     # a longer gap in the log starts a new session


def stops(t, q):
    out, i = [], 0
    while i < len(q):
        j = i
        while j + 1 < len(q) and np.abs(q[j + 1] - q[i]).max() < STILL_RAD and t[j + 1] - t[j] < GAP_S:
            j += 1
        if t[j] - t[i] >= STILL_S and (not out or np.abs(out[-1] - q[i]).max() > NEW_STOP_RAD):
            out.append(q[i].copy())
        i = j + 1
    return out


def sessions(d):
    t, q = d["t"], d["q"]
    if "session" in d:
        return [(t[d["session"] == s], q[d["session"] == s]) for s in np.unique(d["session"])]
    cuts = np.r_[0, np.where(np.diff(t) > GAP_S)[0] + 1, len(t)]
    return [(t[a:b], q[a:b]) for a, b in zip(cuts, cuts[1:])]


client = p.connect(p.DIRECT)
robot = load_robot(client, ROOT / "robot" / "mycobot_280_pi.urdf")
add_floor(client, robot)
quiet_ompl()
rng = np.random.default_rng(0)

moves = []
for day in ["2026-11-21", "2026-12-04"]:
    d = np.load(ROOT / f"data/real_arm/joint_states_{day}.npz")
    for t, q in sessions(d):
        st = stops(t, q)
        moves += [(day, a, b) for a, b in zip(st, st[1:])]
print(f"{len(moves)} real moves")

rows = []
for k, (day, a, b) in enumerate(moves):
    if not (is_valid(robot, a.tolist()) and is_valid(robot, b.tolist())):
        rows.append({"day": day, "valid": False})
        continue
    r = solve(robot, a.tolist(), b.tolist(), "RRTConnect", PROBE_S, seed=k + 1)
    f = problem_features(robot, {"start_q": a, "goal_q": b}, rng)
    rows.append({"day": day, "valid": True, "probe_solved": bool(r.solved_exact),
                 "probe_ms": r.time_s * 1000, "feat_ms": f["feat_time_ms"],
                 "base_turn_deg": float(np.degrees(abs(b[0] - a[0]))),
                 "joint_distance": f["joint_distance"],
                 "base_sweep_blocked": f["base_sweep_blocked"],
                 "upright_route_free": f["upright_route_free"],
                 "line_collision_fraction": f["line_collision_fraction"]})

ok = [r for r in rows if r["valid"]]
solved = [r for r in ok if r["probe_solved"]]
pm = np.array([r["probe_ms"] for r in solved])
fm = np.array([r["feat_ms"] for r in ok])
turn = np.array([r["base_turn_deg"] for r in ok])
res = {"n_moves": len(rows), "n_valid": len(ok),
       "n_per_day": {d: sum(r["day"] == d for r in rows) for d in ["2026-11-21", "2026-12-04"]},
       "n_probe_solved": len(solved), "probe_s": PROBE_S,
       "probe_ms_median": float(np.median(pm)), "probe_ms_max": float(pm.max()),
       "feat_ms_median": float(np.median(fm)),
       "base_turn_deg_median": float(np.median(turn)), "base_turn_deg_max": float(turn.max()),
       "n_base_sweep_blocked": int(sum(r["base_sweep_blocked"] > 0 for r in ok)),
       "n_line_blocked": int(sum(r["line_collision_fraction"] > 0 for r in ok)),
       "n_gave_up": len(ok) - len(solved),
       "note": "scene = arm + table only; moves taken from stops in the 21 Nov and 4 Dec logs",
       "moves": rows}
for k, v in res.items():
    if k != "moves":
        print(f"{k}: {v}")
(ROOT / "results" / "real_arm").mkdir(parents=True, exist_ok=True)
(ROOT / "results" / "real_arm" / "real_moves.json").write_text(json.dumps(res, indent=1) + "\n")
print("wrote results/real_arm/real_moves.json")
