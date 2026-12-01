"""Loading the myCobot into PyBullet and asking "is this configuration in collision?".

This is the single most performance-critical thing in the project. A sampling-based
planner calls `in_collision` tens of thousands of times per solve, so everything here
is written to avoid work rather than to be clever.

Collision detection is exact-contact based: reset the joints, run one collision pass,
then ask whether any contact points exist. A configuration is *invalid* if the robot
touches an obstacle or touches itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pybullet as p

# Gripper link pairs that overlap at EVERY configuration, so they are never checked.
# The two finger hulls are rigid relative to each other (the fingers are fixed at the
# holding opening) and their gear links meet in the middle of the palm: the hulls
# overlap by ~1.5 mm whatever the arm does. Every other gripper pair is either a
# parent-child pair (PyBullet already skips those) or touches in only some configs.
# tests/test_gripper.py re-derives this from 2000 random configs.
GRIPPER_SELF_COLLISION_FILTERS = [("gripper_left", "gripper_right")]

# Links the held object may touch: it sits between the finger pads, and the finger
# hulls (convex, so they also fill the space between the finger links) reach into it.
HELD_IGNORED_LINKS = ("gripper_base", "gripper_left", "gripper_right", "tcp", "joint6_flange")

# A held object must be dynamic. PyBullet never reports contacts between two static
# (mass 0) bodies, so a static held box would pass silently through every scene box
# and the floor. The value is irrelevant otherwise: nothing is ever simulated.
HELD_MASS_KG = 0.05


@dataclass
class Held:
    """An object in the gripper: its PyBullet body and where it sits in the tcp frame."""

    body_id: int
    size: tuple[float, float, float]
    tcp_to_object_pos: tuple[float, float, float]
    tcp_to_object_orn: tuple[float, float, float, float]   # quaternion xyzw


@dataclass
class Robot:
    """Everything the collision checker and the OMPL state space need.

    `joint_indices` holds only the movable joints, in URDF order, so a config vector
    lines up with it element by element. `lower`/`upper` become the OMPL bounds.
    `links` maps link name -> PyBullet link index (the base is -1). `held` is the
    object in the gripper, or None (always None for the arm-only URDF).
    """

    body_id: int
    client: int
    joint_indices: list[int]
    joint_names: list[str]
    lower: list[float]
    upper: list[float]
    links: dict[str, int] = field(default_factory=dict)
    held: Held | None = None

    @property
    def dof(self) -> int:
        return len(self.joint_indices)

    @property
    def has_gripper(self) -> bool:
        return "tcp" in self.links


def load_robot(client: int, urdf_path: str | Path) -> Robot:
    """Load the arm with self-collision on, and read its joint limits from the URDF.

    Self-collision has to exclude parent-child link pairs. Adjacent links overlap by
    design at every joint, so without the exclusion flag literally every configuration
    reports a contact and the planner can never find a valid state.
    """
    urdf_path = Path(urdf_path).resolve()

    # Meshes are referenced relative to the URDF, so PyBullet needs its folder.
    p.setAdditionalSearchPath(str(urdf_path.parent), physicsClientId=client)

    # Bullet keeps contact points between queries and only refreshes their distance, so
    # a stale point can sit a fraction of a mm on the wrong side of zero. A tiny breaking
    # threshold makes it drop them: history-dependent verdicts went from 1 to 0 in 19,200
    # near-contact checks, with no verdict change and no slowdown (checked 20 Oct 2026).
    p.setPhysicsEngineParameter(contactBreakingThreshold=1e-4, physicsClientId=client)

    body_id = p.loadURDF(
        str(urdf_path),
        useFixedBase=True,
        flags=p.URDF_USE_SELF_COLLISION | p.URDF_USE_SELF_COLLISION_EXCLUDE_PARENT,
        physicsClientId=client,
    )

    joint_indices: list[int] = []
    joint_names: list[str] = []
    lower: list[float] = []
    upper: list[float] = []
    links: dict[str, int] = {p.getBodyInfo(body_id, physicsClientId=client)[0].decode(): -1}

    for index in range(p.getNumJoints(body_id, physicsClientId=client)):
        info = p.getJointInfo(body_id, index, physicsClientId=client)
        links[info[12].decode()] = index           # child link of joint i = link i
        joint_type = info[2]
        if joint_type == p.JOINT_FIXED:
            continue
        joint_indices.append(index)
        joint_names.append(info[1].decode())
        lower.append(info[8])
        upper.append(info[9])

    robot = Robot(body_id, client, joint_indices, joint_names, lower, upper, links)
    for name_a, name_b in GRIPPER_SELF_COLLISION_FILTERS:
        if name_a in links and name_b in links:    # only the gripper URDF has these
            p.setCollisionFilterPair(body_id, body_id, links[name_a], links[name_b], 0,
                                     physicsClientId=client)
    return robot


def attach_held(robot: Robot, size, tcp_to_object_pos,
                tcp_to_object_orn=(0.0, 0.0, 0.0, 1.0)) -> Held:
    """Put a box of full edge lengths `size` (m) in the gripper, at a fixed pose in the
    tcp frame. From now on set_config carries it along and in_collision checks it.

    It is filtered against the gripper (it is held there on purpose) and stays active
    against the arm links, the base, scene boxes and the floor.
    """
    if not robot.has_gripper:
        raise ValueError("this robot has no tcp link; load robot/mycobot_280_pi_gripper.urdf")
    if robot.held is not None:
        detach_held(robot)
    client = robot.client
    shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=[s / 2 for s in size],
                                   physicsClientId=client)
    body = p.createMultiBody(baseMass=HELD_MASS_KG, baseCollisionShapeIndex=shape,
                             basePosition=[0.0, 0.0, -10.0], physicsClientId=client)
    # Never let Bullet put it to sleep: two inactive bodies are not collided.
    p.changeDynamics(body, -1, activationState=p.ACTIVATION_STATE_DISABLE_SLEEPING,
                     physicsClientId=client)
    for name in HELD_IGNORED_LINKS:
        p.setCollisionFilterPair(robot.body_id, body, robot.links[name], -1, 0,
                                 physicsClientId=client)
    robot.held = Held(body, tuple(size), tuple(tcp_to_object_pos), tuple(tcp_to_object_orn))
    _place_held(robot)
    return robot.held


def centred_grasp(size, pad_height: float = 0.75):
    """tcp -> object transform for a box held centred between the pads, its height axis
    (object z) along the approach axis (tcp z), its 25 mm side (object x) across the
    fingers (tcp x), and the pads at `pad_height` of the height from the object's
    bottom. The bottom is the end that sticks out past the fingertips (+tcp z)."""
    return (0.0, 0.0, (pad_height - 0.5) * size[2]), (0.0, 0.0, 0.0, 1.0)


def detach_held(robot: Robot) -> None:
    """Remove the held object's body. The robot is then exactly the gripper-only model."""
    if robot.held is not None:
        p.removeBody(robot.held.body_id, physicsClientId=robot.client)
        robot.held = None


def tcp_pose(robot: Robot):
    """World (position, quaternion xyzw) of the tcp link frame for the current joints."""
    state = p.getLinkState(robot.body_id, robot.links["tcp"], computeForwardKinematics=True,
                           physicsClientId=robot.client)
    return state[4], state[5]                      # URDF link frame, not the inertial frame


def _place_held(robot: Robot) -> None:
    held = robot.held
    position, orientation = tcp_pose(robot)
    position, orientation = p.multiplyTransforms(position, orientation,
                                                 held.tcp_to_object_pos, held.tcp_to_object_orn)
    p.resetBasePositionAndOrientation(held.body_id, position, orientation,
                                      physicsClientId=robot.client)


def set_config(robot: Robot, config) -> None:
    """Teleport the joints. resetJointState skips the physics solver, which is what
    we want — this is geometric planning, nothing is being simulated. A held object
    is moved with the tcp."""
    for joint, value in zip(robot.joint_indices, config):
        p.resetJointState(robot.body_id, joint, value, physicsClientId=robot.client)
    if robot.held is not None:
        _place_held(robot)


def in_collision(robot: Robot, obstacles: list[int] | None = None) -> bool:
    """True if the current configuration touches anything, including itself.

    One `getContactPoints(bodyA=robot)` call returns every contact involving the
    robot — self-contacts and obstacle contacts alike — so this costs the same
    whether the scene holds one box or twenty. Querying per obstacle instead would
    scale with scene size, and scene size is exactly what we vary.

    Every non-robot body in these worlds is an obstacle, so any contact at all
    means invalid. `obstacles` is accepted only to keep the call site explicit;
    it is not needed to get the right answer.

    Assumes the joints have already been set. Kept separate from `set_config` so a
    caller can reuse a configuration for other queries without paying twice.

    Only real penetration (contact distance < 0) counts. PyBullet also reports
    near-contacts a millimetre or two apart, but only if its contact cache saw that
    pair recently, so counting those made the verdict depend on what was checked
    before: a start could be "free" in a fresh world and "in collision" after a
    planner had worked near it (this crashed ML-6 night 1). Penetrations are found
    on every pass, so this rule gives the same answer whatever came before.

    With a held object, its own contacts (scene, floor, base) are checked the same way.
    Its contacts with the arm already show up in the robot's list.
    """
    client = robot.client
    p.performCollisionDetection(physicsClientId=client)
    if any(contact[8] < 0.0
           for contact in p.getContactPoints(bodyA=robot.body_id, physicsClientId=client)):
        return True
    if robot.held is None:
        return False
    return any(contact[8] < 0.0
               for contact in p.getContactPoints(bodyA=robot.held.body_id, physicsClientId=client))


def is_valid(robot: Robot, config, obstacles: list[int] | None = None) -> bool:
    """The state validity check OMPL calls. Valid means collision-free."""
    set_config(robot, config)
    return not in_collision(robot, obstacles)
