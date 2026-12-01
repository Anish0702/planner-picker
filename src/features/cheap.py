"""The cheap features: what a robot can compute in milliseconds before it plans.

Only the scene file and the start/goal configurations are used, never anything a
planner produced, so there is no leakage from the labels. Each problem's extraction
is timed, because that time is charged against every gain we report.

Collision checks use the same world as data generation (arm URDF + floor + boxes).
"""

from __future__ import annotations

import time

import numpy as np
import pybullet as p

from src.sim.robot import Robot, is_valid
from src.sim.scene import Scene

FAMILIES = ["table", "shelf", "bin", "fixture"]
N_LINE = 20            # interpolated configurations on the straight start-goal line
N_NEAR = 20            # random perturbations around each end
NEAR_SIGMA = 0.1       # rad
FLANGE_LINK = 6

N_SWEEP = 24          # upright configurations along joint 1, start angle -> goal angle
N_TUCK = 10           # interpolated configurations between an end and its upright pose

FEATURE_COLUMNS = (
    ["n_obstacles", "obstacle_volume", "joint_distance", "joint1_distance",
     "line_collision_fraction", "start_free", "goal_free", "goal_limit_margin",
     "goal_manipulability",
     # v2 (18 Nov): the base-sweep test, aimed at the dominant failure mechanism
     "base_sweep_blocked", "start_to_upright_blocked", "upright_to_goal_blocked",
     "upright_route_free"]
    + [f"family_{f}" for f in FAMILIES]
)


def scene_features(scene: Scene) -> dict:
    """Counted once per scene: straight from the scene file."""
    out = {"n_obstacles": len(scene.objects),
           "obstacle_volume": float(sum(b.volume for b in scene.objects))}
    out.update({f"family_{f}": int(scene.family == f) for f in FAMILIES})
    return out


def manipulability(robot: Robot, q) -> float:
    """sqrt(det(J J^T)) of the flange's linear Jacobian (3x6): how freely the
    gripper can move in any direction from this pose. Near 0 = close to a singularity."""
    zeros = [0.0] * robot.dof
    linear, _ = p.calculateJacobian(robot.body_id, FLANGE_LINK, [0.0, 0.0, 0.0],
                                    list(q), zeros, zeros, physicsClientId=robot.client)
    j = np.asarray(linear)
    return float(np.sqrt(max(np.linalg.det(j @ j.T), 0.0)))


def free_fraction(robot: Robot, q, rng: np.random.Generator) -> float:
    """Share of nearby configurations that are collision-free: how cramped an end is."""
    q = np.asarray(q)
    near = np.clip(q + rng.normal(0.0, NEAR_SIGMA, size=(N_NEAR, len(q))),
                   robot.lower, robot.upper)
    return float(np.mean([is_valid(robot, c.tolist()) for c in near]))


def blocked_fraction(robot: Robot, configs) -> float:
    return float(np.mean([not is_valid(robot, list(c)) for c in configs]))


def base_sweep_features(robot: Robot, start: np.ndarray, goal: np.ndarray) -> dict:
    """Can the arm go start -> upright -> rotate the base -> upright -> goal?

    Joint 1 cannot wrap around (±2.93 rad), so an obstacle the upright arm cannot sweep
    past splits the free space in two: the main reason problems end up unsolvable.
    "Upright" = every joint at 0 except joint 1. If all three legs are free at this
    resolution, an easy path almost surely exists (a heuristic, not a proof); a blocked
    sweep is a strong hint that start and goal lie in different regions.
    """
    def upright(j1):
        return np.r_[j1, np.zeros(len(start) - 1)]

    sweep = [upright(a) for a in np.linspace(start[0], goal[0], N_SWEEP)]
    t = np.linspace(0, 1, N_TUCK)
    to_up = [start + s * (upright(start[0]) - start) for s in t]
    from_up = [upright(goal[0]) + s * (goal - upright(goal[0])) for s in t]
    out = {"base_sweep_blocked": blocked_fraction(robot, sweep),
           "start_to_upright_blocked": blocked_fraction(robot, to_up),
           "upright_to_goal_blocked": blocked_fraction(robot, from_up)}
    out["upright_route_free"] = int(max(out.values()) == 0.0)
    return out


def problem_features(robot: Robot, problem: dict, rng: np.random.Generator) -> dict:
    """Per-problem features, with the scene already built. Returns them plus feat_time_ms."""
    began = time.perf_counter()
    start, goal = np.asarray(problem["start_q"]), np.asarray(problem["goal_q"])
    line = [start + t * (goal - start) for t in np.linspace(0, 1, N_LINE + 2)[1:-1]]
    lower, upper = np.asarray(robot.lower), np.asarray(robot.upper)
    out = {
        "joint_distance": float(np.linalg.norm(goal - start)),
        "joint1_distance": float(abs(goal[0] - start[0])),
        "line_collision_fraction": float(np.mean([not is_valid(robot, c.tolist()) for c in line])),
        "start_free": free_fraction(robot, start, rng),
        "goal_free": free_fraction(robot, goal, rng),
        "goal_limit_margin": float(np.min(np.minimum(goal - lower, upper - goal))),
        "goal_manipulability": manipulability(robot, goal),
        **base_sweep_features(robot, start, goal),
    }
    out["feat_time_ms"] = (time.perf_counter() - began) * 1000
    return out
