"""Check the real myCobot 280 Pi's joint limits against our URDF, especially joint 1.

The base-sweep feature assumes joint 1 stops at +-2.9321 rad (+-168.0 deg), as in
robot/mycobot_280_pi.urdf. The 21 Nov ROS logs only covered joint 1 from -28.5 to 4.6 deg,
so they say nothing about the ends of the range. This script asks the arm's firmware.

Two modes:
  read (default)  No motion. Reads the current angles and the firmware min/max for all six
                  joints, compares them with the URDF and writes results/real_arm/joint_limits.json.
  --move          Also drives joint 1 to its firmware limits and reads back where it got to.
                  Asks before every motion. The arm first goes to the all-zero pose (straight
                  up), so the base rotation then spins the arm in place.

Runs from WSL Ubuntu-24.04 with the venv that already has pymycobot (nothing is installed):
  ~/venvs/lerobot/bin/python /mnt/d/MLProject/scripts/26_joint1_limit_check.py --ip 192.168.137.68
The Pi must be running Server_280.py (port 9000).
"""
import argparse
import json
import math
import re
import socket
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URDF = ROOT / "robot" / "mycobot_280_pi.urdf"
OUT = ROOT / "results" / "real_arm" / "joint_limits.json"
JOINTS = ["joint2_to_joint1", "joint3_to_joint2", "joint4_to_joint3",
          "joint5_to_joint4", "joint6_to_joint5", "joint6output_to_joint6"]


def urdf_limits_deg():
    text = URDF.read_text(encoding="utf8")
    out = []
    for name in JOINTS:
        m = re.search(r'<joint name="%s".*?<limit[^>]*lower\s*=\s*"([-\d.]+)"\s*upper\s*=\s*"([-\d.]+)"' % name,
                      text, re.S)
        out.append([round(math.degrees(float(m.group(1))), 1), round(math.degrees(float(m.group(2))), 1)])
    return out


def retry(fn, *args, tries=5):
    for _ in range(tries):
        try:
            v = fn(*args)
        except Exception:  # noqa: BLE001 - socket hiccups come back as many exception types
            v = None
        if v not in (None, -1, [], -1.0):
            return v
        time.sleep(0.2)
    return None


def connect(ip, port):
    from pymycobot import MyCobot280Socket
    old = socket.getdefaulttimeout()
    socket.setdefaulttimeout(5)
    try:
        arm = MyCobot280Socket(ip, port)
    finally:
        socket.setdefaulttimeout(old)
    time.sleep(0.5)
    return arm


def wait_joint(arm, joint, target, timeout=20.0):
    """Poll until joint stops moving (or reaches target). Returns the last reading in degrees."""
    t0, last, still_since = time.time(), None, None
    while time.time() - t0 < timeout:
        a = retry(arm.get_angles)
        if a:
            cur = a[joint - 1]
            if abs(cur - target) < 1.0:
                return cur
            if last is not None and abs(cur - last) < 0.3:
                still_since = still_since or time.time()
                if time.time() - still_since > 1.5:
                    return cur
            else:
                still_since = None
            last = cur
        time.sleep(0.25)
    return last


def ask(prompt):
    return input(prompt + " Type yes to go, anything else to skip: ").strip().lower() == "yes"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", default="192.168.137.68")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--move", action="store_true", help="also drive joint 1 to its limits (asks first)")
    ap.add_argument("--speed", type=int, default=15, help="pymycobot speed 1-100, default slow")
    args = ap.parse_args()

    urdf = urdf_limits_deg()
    try:
        arm = connect(args.ip, args.port)
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"Cannot connect to {args.ip}:{args.port} ({exc}). Check the cable, ping the Pi, "
                 "and start Server_280.py on the Pi.")
    angles = retry(arm.get_angles)
    print("current angles (deg):", angles)
    if angles is None:
        sys.exit("No reading from the arm. Is Server_280.py running on the Pi and the arm powered?")

    fw = []
    print(f"\n{'joint':6} {'firmware min':>13} {'firmware max':>13} {'URDF min':>9} {'URDF max':>9}")
    for j in range(1, 7):
        lo, hi = retry(arm.get_joint_min_angle, j), retry(arm.get_joint_max_angle, j)
        fw.append([lo, hi])
        print(f"{j:<6} {str(lo):>13} {str(hi):>13} {urdf[j-1][0]:>9} {urdf[j-1][1]:>9}")

    result = {"time": datetime.now().isoformat(timespec="seconds"), "ip": args.ip,
              "angles_at_start_deg": angles, "firmware_limits_deg": fw, "urdf_limits_deg": urdf,
              "joint1_motion": None}
    j1 = fw[0]
    if j1[0] is not None and j1[1] is not None:
        d = max(abs(j1[0] - urdf[0][0]), abs(j1[1] - urdf[0][1]))
        print(f"\njoint 1: firmware {j1[0]} .. {j1[1]} deg, URDF {urdf[0][0]} .. {urdf[0][1]} deg, "
              f"largest difference {d:.1f} deg")

    if args.move:
        if j1[0] is None or j1[1] is None:
            print("Firmware limits for joint 1 not readable, so no motion test.")
        else:
            motion = []
            print("\nMOTION 1: all six joints go to 0 deg (arm straight up), slowly. "
                  "Clear the space around and above the arm.")
            if ask("Move to the straight-up pose?"):
                arm.send_angles([0, 0, 0, 0, 0, 0], args.speed)
                time.sleep(1.0)
                for j in range(1, 7):
                    wait_joint(arm, j, 0.0)
                print("now at", retry(arm.get_angles))
                print(f"\nMOTION 2: only the base turns, to {j1[1]} deg, back to 0, to {j1[0]} deg, back to 0. "
                      "The arm stays upright and spins in place.")
                if ask("Turn the base?"):
                    for target in [j1[1], 0.0, j1[0], 0.0]:
                        try:
                            arm.send_angle(1, float(target), args.speed)
                        except Exception as exc:  # noqa: BLE001 - pymycobot range check
                            print(f"  command {target} refused by pymycobot: {exc}")
                            motion.append({"commanded": target, "reached": None, "error": str(exc)})
                            continue
                        time.sleep(1.0)
                        reached = wait_joint(arm, 1, float(target))
                        print(f"  commanded {target:7.1f}  reached {reached}")
                        motion.append({"commanded": target, "reached": reached})
            result["joint1_motion"] = motion

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2))
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
