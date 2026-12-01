"""Transport and slip recovery.

Slip is assessed from the controller's own measurements: finger contacts
and the part's measured pose in the hand compared with the pose recorded
when the grasp was verified. Recovery holds the arm, lets the situation
settle, and then continues, regrasps from a support, or escalates.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.observations import SUPPORTS

MINOR_TRANSLATION_M = 0.010
MINOR_ROTATION_RAD = math.radians(10.0)


class GraspState(StrEnum):
    SECURE = "secure"                # both fingers, small in-hand motion
    SHIFTED = "shifted"              # both fingers, large translation
    ROTATED = "rotated"              # both fingers, large rotation in the hand
    PARTIAL = "partial"              # one finger only
    LOST_ON_SUPPORT = "lost_on_support"  # out of the hand, on a known support
    LOST = "lost"                    # out of the hand, on no known support


@dataclass(frozen=True)
class SlipAssessment:
    state: GraspState
    translation_m: float
    rotation_rad: float
    forces_n: tuple[float, float]
    supports: tuple[str, ...]

    def to_measurements(self) -> dict[str, float]:
        return {"slip_translation_m": self.translation_m,
                "slip_rotation_rad": self.rotation_rad,
                "left_force_n": self.forces_n[0], "right_force_n": self.forces_n[1]}


def assess_slip(cell: CncCell) -> SlipAssessment:
    """Classify the grasp against the in-hand pose recorded at the last
    verified grasp (``robot.held``)."""
    robot = cell.robot
    contact = robot.gripper.contact()
    forces = (contact.left_force_n, contact.right_force_n)
    supports = tuple(s for s in SUPPORTS if robot.touching(s))
    translation = rotation = float("nan")
    if robot.held is not None:
        reference = robot.held.tcp_from_object
        tcp = cell.data.site_xmat[cell.model.site("tcp").id].reshape(3, 3)
        relative = reference.rotation.T @ (tcp.T @ robot.part_pose().rotation)
        translation = float(np.linalg.norm(robot.part_in_tcp() - reference.position))
        rotation = math.acos(max(-1.0, min(1.0, (float(np.trace(relative)) - 1) / 2)))
    if contact.both:
        if robot.held is None or translation > MINOR_TRANSLATION_M:
            state = GraspState.SHIFTED
        elif rotation > MINOR_ROTATION_RAD:
            state = GraspState.ROTATED
        else:
            state = GraspState.SECURE
    elif max(forces) > 0.0:
        state = GraspState.PARTIAL
    else:
        state = GraspState.LOST_ON_SUPPORT if supports else GraspState.LOST
    return SlipAssessment(state, translation, rotation, forces, supports)
