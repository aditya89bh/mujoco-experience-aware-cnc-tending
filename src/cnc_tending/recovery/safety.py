"""Physical safety context for recovery decisions.

Everything here is measured from the cell the way the controller already
measures it (observations, the machine's own door, vise and hazard-region
checks, and contacts on the robot). It is the input to eligibility
checks and safe stopping, independent of any recovery policy.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from cnc_tending.machine.controller import MachineState
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.observations import observe


class PartControl(StrEnum):
    HELD = "held"            # both fingers press the part
    CLAMPED = "clamped"      # the vise clamps it
    SUPPORTED = "supported"  # resting on a tray or the fixture
    PARTIAL = "partial"      # one finger only, no support: control is uncertain
    LOOSE = "loose"          # no grasp and no known support: dropped or adrift


@dataclass(frozen=True)
class SafetyContext:
    time_s: float
    arm_q: tuple[float, ...]
    tcp_position_m: tuple[float, float, float]
    part_control: PartControl
    part_supports: tuple[str, ...]
    part_position_m: tuple[float, float, float]
    machine_state: str
    door_position_m: float
    door_open: bool
    door_closed: bool
    vise_state: str
    seated: bool                         # the machine's own seating measurement
    robot_in_machine: tuple[str, ...]    # robot geoms inside the hazard region
    robot_contacts: tuple[str, ...]      # robot touching anything but the part

    @property
    def machining(self) -> bool:
        return self.machine_state == MachineState.MACHINING.value

    @property
    def machine_fault(self) -> bool:
        return self.machine_state == MachineState.FAULT.value

    @property
    def holding(self) -> bool:
        return self.part_control is PartControl.HELD

    @property
    def part_under_control(self) -> bool:
        return self.part_control in (PartControl.HELD, PartControl.CLAMPED,
                                     PartControl.SUPPORTED)

    @property
    def robot_clear_of_machine(self) -> bool:
        return not self.robot_in_machine


def _robot_contacts(cell: CncCell) -> tuple[str, ...]:
    model, data, arm = cell.model, cell.data, cell.robot.arm
    part = arm.workpiece_body
    found = []
    for contact in data.contact[:data.ncon]:
        b1 = int(model.geom_bodyid[contact.geom1])
        b2 = int(model.geom_bodyid[contact.geom2])
        robot1, robot2 = b1 in arm.robot_bodies, b2 in arm.robot_bodies
        if robot1 == robot2 or part in (b1, b2):
            continue  # not robot-vs-world, or the part (grasping is expected)
        other = contact.geom2 if robot1 else contact.geom1
        found.append(model.geom(other).name or model.body(b2 if robot1 else b1).name)
    return tuple(sorted(set(found)))


def safety_context(cell: CncCell) -> SafetyContext:
    o = observe(cell)
    machine = cell.machine
    if min(o.finger_forces_n) > 0.0:
        control = PartControl.HELD
    elif o.vise_state == "clamped":
        control = PartControl.CLAMPED
    elif o.part_supports:
        control = PartControl.SUPPORTED
    elif max(o.finger_forces_n) > 0.0:
        control = PartControl.PARTIAL
    else:
        control = PartControl.LOOSE
    part_names = {cell.model.geom(g).name for g in machine._part_geoms}
    robot_inside = tuple(n for n in machine.hazard_intrusions() if n not in part_names)
    return SafetyContext(
        time_s=o.time_s, arm_q=o.arm_q, tcp_position_m=o.tcp_position_m,
        part_control=control, part_supports=o.part_supports,
        part_position_m=o.part_position_m, machine_state=o.machine_state,
        door_position_m=o.door_position_m, door_open=machine.door_open(),
        door_closed=machine.door_closed(), vise_state=o.vise_state,
        seated=machine.correctly_seated(), robot_in_machine=robot_inside,
        robot_contacts=_robot_contacts(cell))
