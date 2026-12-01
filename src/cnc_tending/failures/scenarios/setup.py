"""Environmental variation applied at episode setup (F01-F03).

These change the initial configuration only, through
``PhysicsOps.place_free_body`` (refused once the episode has started) and
restorable model overrides. The controller is not told about them; it sees
the changed scene through its normal observations.
"""

from __future__ import annotations

import math

import numpy as np

from cnc_tending.failures.injector import Injection, InjectionContext
from cnc_tending.failures.streams import FAILURE_PARAMETERS

PART_BODY = "raw_workpiece"
PART_JOINT = "workpiece_free"


def direction_rad(injection: Injection, ctx: InjectionContext) -> float:
    """The configured direction, or one drawn from the episode's failure
    parameter stream (independent of every nominal random source)."""
    if "direction_deg" in injection.parameters:
        degrees = injection.parameters["direction_deg"]
    else:
        degrees = float(ctx.streams.stream(FAILURE_PARAMETERS).uniform(0.0, 360.0))
    injection.record.measurements["direction_deg"] = degrees
    return math.radians(degrees)


def part_pose(ctx: InjectionContext) -> tuple[np.ndarray, np.ndarray]:
    data, model = ctx.cell.data, ctx.cell.model
    adr = int(model.joint(PART_JOINT).qposadr[0])
    return data.qpos[adr:adr + 3].copy(), data.qpos[adr + 3:adr + 7].copy()


class PartDisplacement(Injection):
    """F01: the raw part starts displaced in the tray plane."""

    def activate(self, ctx: InjectionContext) -> None:
        angle = direction_rad(self, ctx)
        distance = self.parameters["displacement_m"]
        position, quaternion = part_pose(ctx)
        shift = distance * np.array((math.cos(angle), math.sin(angle), 0.0))
        ctx.physics.place_free_body(PART_JOINT, tuple(position + shift),
                                    tuple(quaternion))
        self.record.measurements.update(
            nominal_x_m=float(position[0]), nominal_y_m=float(position[1]),
            shift_x_m=float(shift[0]), shift_y_m=float(shift[1]))
        self.record.consequences.append(
            f"part starts {distance * 1e3:.1f} mm from its nominal position")
