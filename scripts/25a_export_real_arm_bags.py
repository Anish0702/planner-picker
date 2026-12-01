"""Copy the joint angles out of the SmolVLA project's 21 Nov /joint_states bags (read-only) into
data/real_arm/joint_states_2026-11-21.npz, plus every taught waypoint. Run with ROS Jazzy python."""
import glob, json, sys
from pathlib import Path
import numpy as np
import rosbag2_py
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import JointState
home = Path.home()
t, q = [], []
for bag in sorted(glob.glob(str(home / "lab_logs/bags/*/"))):
    r = rosbag2_py.SequentialReader()
    r.open(rosbag2_py.StorageOptions(uri=bag, storage_id="mcap"), rosbag2_py.ConverterOptions("", ""))
    while r.has_next():
        topic, data, ts = r.read_next()
        if topic == "/joint_states":
            m = deserialize_message(data, JointState)
            t.append(ts * 1e-9); q.append(list(m.position)[:6]); names = list(m.name)[:6]
wps = []
for f in sorted(glob.glob(str(home / "datasets/*/cell_*.json"))) + sorted(glob.glob(str(home / "ros2_ws/src/*/trajectories/cell_*.json"))):
    for w in json.load(open(f)).get("waypoints", []):
        wps.append(np.radians(w["joints_deg"]))
out = Path(sys.argv[1])
np.savez(out, t=np.array(t), q=np.array(q), names=np.array(names), waypoints=np.array(wps))
print(f"{len(t)} joint states, {len(wps)} taught waypoints -> {out}")
