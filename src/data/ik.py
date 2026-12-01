"""IK goals: goal configurations that put the gripper flange next to an obstacle.

Random joint goals are mostly out in open space, which makes problems easy (pilot v1).
Real tasks end next to things: picking from a shelf, placing on a table. So for the
main run each goal is built from a target point just outside one face of a scene box:

    1. sample a target point a few cm off a random face of a random box
    2. ask PyBullet's IK for joints that put the flange there (position only)
    3. FK residual check: set those joints, read where the flange really is, and
       reject if it is more than MAX_RESIDUAL_M from the target
    4. validity check: reject if the configuration collides

Step 3 matters because PyBullet's IK is a damped least-squares solver that returns its
best effort, never an error. An unreachable target still gives a confident answer,
just with the flange somewhere else. We measure the residual ourselves with FK and
keep it in problems.parquet (`ik_residual_m`).

The goal is the bare flange: no gripper or tool is modelled. That is a stated
limitation of the dataset (a real gripper adds ~6-10 cm past the flange).
"""

from __future__ import annotations

import numpy as np
import pybullet as p

from src.sim.robot import Robot, is_valid, set_config
from src.sim.scene import Box

EE_LINK_NAME = "joint6_flange"
SHOULDER = np.array([0.0, 0.0, 0.13856])   # joint3_to_joint2 frame in the base frame (FK)
MAX_REACH_M = 0.305                        # max shoulder->flange over 50k random configs: 0.302
STANDOFF_M = (0.01, 0.04)                  # flange distance outside the face
MAX_RESIDUAL_M = 0.005
IK_ITERATIONS = 200
IK_ROUNDS = 10
IK_RESTARTS = 4

_ee_link_cache: dict[tuple[int, int], int] = {}


class NoIKGoal(RuntimeError):
    """No target in this scene gave a valid IK goal within the try budget."""


def ee_link_index(robot: Robot) -> int:
    """Index of the flange link, looked up by name once per loaded robot."""
    key = (robot.client, robot.body_id)
    if key not in _ee_link_cache:
        for index in range(p.getNumJoints(robot.body_id, physicsClientId=robot.client)):
            info = p.getJointInfo(robot.body_id, index, physicsClientId=robot.client)
            if info[12].decode() == EE_LINK_NAME:
                _ee_link_cache[key] = index
                break
        else:
            raise ValueError(f"no link named {EE_LINK_NAME!r} in the URDF")
    return _ee_link_cache[key]


def flange_pose(robot: Robot, config) -> tuple[np.ndarray, list[float]]:
    """Forward kinematics: flange position and orientation (quat xyzw) for these joints."""
    set_config(robot, config)
    state = p.getLinkState(robot.body_id, ee_link_index(robot),
                           computeForwardKinematics=True, physicsClientId=robot.client)
    return np.array(state[4]), list(state[5])   # link frame, not the centre of mass


def flange_position(robot: Robot, config) -> np.ndarray:
    return flange_pose(robot, config)[0]


def sample_face_target(box: Box, rng: np.random.Generator) -> dict:
    """A point a few cm outside a random face of the box (never the bottom face).

    Picked in the box's own frame (axis, side, spot on the face), then rotated into
    the base frame with the box's quaternion. "Bottom" is judged in the box frame,
    which is only right because our generators rotate boxes about z (yaw) only.
    Returns the point plus the face description, which is saved for analysis.
    """
    half = np.array(box.size) / 2
    while True:
        axis, side = int(rng.integers(3)), int(rng.choice([-1, 1]))
        if not (axis == 2 and side < 0):
            break
    standoff = float(rng.uniform(*STANDOFF_M))
    local = rng.uniform(-half, half)
    local[axis] = side * (half[axis] + standoff)
    rotation = np.array(p.getMatrixFromQuaternion(box.orientation)).reshape(3, 3)
    return {"target": np.array(box.position) + rotation @ local,
            "axis": axis, "side": side, "standoff_m": standoff,
            "inward_normal": (-side * rotation[:, axis]).tolist()}


def reachable(target: np.ndarray, floor_top: float) -> bool:
    """Cheap pre-filter so IK isn't wasted on points the arm can't get to."""
    return (np.linalg.norm(target - SHOULDER) <= MAX_REACH_M
            and target[2] > floor_top + STANDOFF_M[0])


def solve_ik(robot: Robot, target: np.ndarray,
             rng: np.random.Generator) -> tuple[list[float], float, str]:
    """Position-only IK with random restarts. Returns (q, FK residual, outcome).

    outcome is "ok" (within MAX_RESIDUAL_M and collision-free), "collision" (some
    restart reached the target but every one that did collides) or "residual" (no
    restart reached it). Orientation is left free: any approach direction is fine.

    IK is local: from a bad start it can jam against a joint limit (joint1 can't wrap
    around), and the first posture it finds next to an obstacle may collide while
    another (elbow up vs down) would not. So a restart only counts as success if it
    passes both checks; stopping at the first one in reach would bias goals away
    from the tucked-in, near-obstacle targets this module exists to produce.
    """
    best_q, best_err, reached = None, np.inf, False
    for _ in range(IK_RESTARTS):
        q = _refine_ik(robot, target, rng.uniform(robot.lower, robot.upper))
        err = float(np.linalg.norm(flange_position(robot, q) - target))
        if err <= MAX_RESIDUAL_M:
            reached = True
            if is_valid(robot, q):
                return q, err, "ok"
        if err < best_err:
            best_q, best_err = q, err
    return best_q, best_err, "collision" if reached else "residual"


def _refine_ik(robot: Robot, target: np.ndarray, q_start: np.ndarray) -> list[float]:
    """Re-run PyBullet IK from its own (clipped) answer until FK agrees to 0.1 mm.

    One IK call often stops a few mm short. Passing the joint limits turns on
    PyBullet's null-space IK, which keeps it inside them (single-start success went
    from 52% to 66% on reachable targets); the clip is a safety net.
    """
    lower, upper = np.array(robot.lower), np.array(robot.upper)
    q = np.asarray(q_start)
    for _ in range(IK_ROUNDS):
        set_config(robot, q)
        q = np.clip(p.calculateInverseKinematics(
            robot.body_id, ee_link_index(robot), target.tolist(),
            lowerLimits=robot.lower, upperLimits=robot.upper,
            jointRanges=(upper - lower).tolist(), restPoses=q.tolist(),
            maxNumIterations=IK_ITERATIONS, residualThreshold=1e-5,
            physicsClientId=robot.client)[:robot.dof], lower, upper)
        if np.linalg.norm(flange_position(robot, q) - target) < 1e-4:
            break
    return q.tolist()


def sample_ik_goal(robot: Robot, boxes: list[Box], rng: np.random.Generator,
                   floor_top: float, max_tries: int = 500) -> tuple[list[float], float, dict, dict]:
    """Try targets until one gives a reachable, collision-free IK goal.

    Returns (goal config, FK residual in metres, rejection counts, target record).
    The target record (point, box index, face, standoff, flange orientation) goes to
    the ik_targets.json sidecar; it can't be recovered from the residual later.
    Raises NoIKGoal if nothing works in `max_tries` targets.
    Assumes the scene is already built in the robot's PyBullet client.
    """
    rejected = {"unreachable": 0, "residual": 0, "collision": 0}
    for _ in range(max_tries):
        box_index = int(rng.integers(len(boxes)))
        face = sample_face_target(boxes[box_index], rng)
        if not reachable(face["target"], floor_top):
            rejected["unreachable"] += 1
            continue
        q, residual, outcome = solve_ik(robot, face["target"], rng)
        if outcome != "ok":
            rejected[outcome] += 1
            continue
        record = {**face, "target": face["target"].tolist(), "box_index": box_index,
                  "flange_quat_xyzw": flange_pose(robot, q)[1]}
        return q, residual, rejected, record
    raise NoIKGoal(f"no IK goal in {max_tries} tries: {rejected}")
