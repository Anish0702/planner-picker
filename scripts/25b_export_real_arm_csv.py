"""Copy the joint angles from the 4 Dec 2026 lab session into data/real_arm/.

On 4 Dec the arm ran a vision pick-and-place program for about 100 minutes (single picks,
3-block towers, rows, a 2x2 square). A small ROS logger wrote /joint_states (what the arm
actually did) and the commanded targets to CSV files, one per session:
    <time_s>,<actual|target>,<j1>,...,<j6>      angles in rad, URDF joint order
The files belong to the other lab project and are only read here.

Run:  python scripts/25b_export_real_arm_csv.py <folder with joints_run*.csv>
Writes data/real_arm/joint_states_2026-12-04.npz (t, q, session) with the actual readings.
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
src = Path(sys.argv[1])
t, q, session = [], [], []
for k, f in enumerate(sorted(src.glob("joints_run*.csv"))):
    for line in f.read_text().splitlines():
        r = line.strip().split(",")
        if len(r) >= 8 and r[1] == "actual":
            t.append(float(r[0]))
            q.append([float(x) for x in r[2:8]])
            session.append(k)
out = ROOT / "data" / "real_arm" / "joint_states_2026-12-04.npz"
out.parent.mkdir(parents=True, exist_ok=True)
np.savez(out, t=np.array(t), q=np.array(q), session=np.array(session))
print(f"{len(t)} joint states from {len(set(session))} sessions -> {out.relative_to(ROOT)}")
