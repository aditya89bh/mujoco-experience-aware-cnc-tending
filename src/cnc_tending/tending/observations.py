"""Centralised observations for the tending controller, and evaluator monitors.

``observe`` builds the controller-visible ``Observation`` from exact
simulator state. It stands in for perception and sensing in this phase.
It contains only what a cell controller could plausibly measure (part pose
and size, gripper and fixture contact forces, door and jaw positions,
machine state, arm state). It carries no failure labels or causes, so a
future failure-injection layer can keep its ground truth out of controller
decisions.

``GroundTruthMonitor`` is evaluator-only. It runs as a step hook, records
unintended contacts and dropped parts for scoring, and is never passed to
controller decisions.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import mujoco
import numpy as np

from cnc_tending.fixtures.vise import fixture_contact_forces
from cnc_tending.tending.cnc import CncCell

SUPPORTS = ("input_tray", "output_tray", "fixture_base", "vise_fixed_jaw", "jaw")


@dataclass(frozen=True)
class Observation:
    """Controller-visible state. Lengths in metres, forces in newtons."""

    time_s: float
    machine_state: str
    door_position_m: float
    vise_state: str
    jaw_forces_n: tuple[float, float]
    part_on_fixture_base: bool
    part_position_m: tuple[float, float, float]
    part_tilt_rad: float
    part_extents_m: tuple[float, float, float]
    part_supports: tuple[str, ...]
    finger_forces_n: tuple[float, float]
    finger_separation_m: float
    arm_q: tuple[float, ...]
    tcp_position_m: tuple[float, float, float]
    # Added in Phase 6 for experience memory (not read by the Phase 5 policy):
    part_yaw_rad: float = 0.0       # part x axis about world z
    part_shape: str = ""            # the configured workpiece type
    tcp_yaw_rad: float = 0.0        # gripper x axis about world z
    seating_error_m: float = 0.0    # the machine's own seating measurement
    machined_s: float = 0.0         # machining time accumulated this cycle

    def summary(self) -> dict[str, object]:
        """Compact, JSON-ready record for episode logs and experience memory."""
        record = asdict(self)
        record.pop("arm_q")
        return record


def observe(cell: CncCell) -> Observation:
    robot, machine = cell.robot, cell.machine
    pose = robot.part_pose()
    jaws = fixture_contact_forces(cell.model, cell.data)
    fingers = robot.gripper.contact()
    tcp = robot.tcp_pose()

    def rounded(values: np.ndarray) -> tuple[float, ...]:
        return tuple(round(float(v), 6) for v in np.ravel(values))

    return Observation(
        time_s=round(float(cell.data.time), 6),
        machine_state=machine.state.value,
        door_position_m=round(machine.door_position(), 6),
        vise_state=machine.vise().value,
        jaw_forces_n=(round(jaws.movable_jaw, 3), round(jaws.fixed_jaw, 3)),
        part_on_fixture_base=machine.part_on_fixture(),
        part_position_m=rounded(pose.position),  # type: ignore[arg-type]
        part_tilt_rad=round(float(np.arccos(np.clip(pose.rotation[2, 2], -1, 1))),
                            6),
        part_extents_m=rounded(robot.part_extents()),  # type: ignore[arg-type]
        part_supports=tuple(s for s in SUPPORTS if robot.touching(s)),
        finger_forces_n=(round(fingers.left_force_n, 3),
                         round(fingers.right_force_n, 3)),
        finger_separation_m=round(fingers.separation_m, 6),
        arm_q=rounded(robot.arm.q),
        tcp_position_m=rounded(tcp.position),  # type: ignore[arg-type]
        part_yaw_rad=round(float(np.arctan2(pose.rotation[1, 0],
                                            pose.rotation[0, 0])), 6),
        part_shape=robot.config.workpiece.shape.value,
        tcp_yaw_rad=round(float(np.arctan2(tcp.rotation[1, 0], tcp.rotation[0, 0])),
                          6),
        seating_error_m=round(machine.seating()[0], 6),
        machined_s=round(float(machine.machined_s), 6),
    )


@dataclass
class GroundTruthMonitor:
    """Evaluator-only counters gathered at every simulation step."""

    cell: CncCell
    contact_depth_m: float = 0.001
    unintended_contacts: list[str] = field(default_factory=list)
    drops: list[float] = field(default_factory=list)
    _part: int = -1
    _airborne_steps: int = 0

    def __post_init__(self) -> None:
        self._part = self.cell.model.body("raw_workpiece").id
        self._allowed = {"left_finger", "right_finger", "hand"}

    def __call__(self, data: mujoco.MjData) -> None:
        model = self.cell.model
        robot = self.cell.robot.arm.robot_bodies
        for contact in data.contact[:data.ncon]:
            if contact.dist > -self.contact_depth_m:
                continue
            b1 = int(model.geom_bodyid[contact.geom1])
            b2 = int(model.geom_bodyid[contact.geom2])
            if (b1 in robot) == (b2 in robot):
                continue  # not robot vs world (self contacts are filtered by MuJoCo)
            names = {model.body(b1).name, model.body(b2).name}
            if names & self._allowed and self._part in (b1, b2):
                continue  # gripping the part
            label = "/".join(sorted(model.geom(g).name or model.body(
                model.geom_bodyid[g]).name for g in (contact.geom1, contact.geom2)))
            if label not in self.unintended_contacts:
                self.unintended_contacts.append(label)
        # Dropped: falling fast while touching neither fingers nor a support.
        velocity = np.zeros(6)
        mujoco.mj_objectVelocity(model, data, mujoco.mjtObj.mjOBJ_BODY, self._part,
                                 velocity, 0)
        touching = any(self._part in (int(model.geom_bodyid[c.geom1]),
                                      int(model.geom_bodyid[c.geom2]))
                       for c in data.contact[:data.ncon])
        falling = velocity[5] < -0.3 and not touching
        self._airborne_steps = self._airborne_steps + 1 if falling else 0
        if self._airborne_steps == 10:
            self.drops.append(float(data.time))
