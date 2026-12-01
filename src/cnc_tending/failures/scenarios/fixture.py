"""Fixture-side scenarios (F04, F08, F09, F10, F12).

Static fixture changes are restorable model overrides applied at episode
setup. The controller's calibrated fixture geometry and its planning model
are not updated: they describe the workcell as designed.
"""

from __future__ import annotations

import math

import numpy as np

from cnc_tending.failures.injector import Injection, InjectionContext
from cnc_tending.failures.scenarios.setup import direction_rad

VISE_GEOMS = ("fixture_base", "vise_fixed_jaw")
VISE_BODIES = ("vise_movable_jaw",)

class FixtureDisplacement(Injection):
    """F04: the vise sits away from its calibrated position.

    The fixture base and both jaws move together in the horizontal plane.
    Both the robot's and the machine's fixture calibration are measured
    from the designed model at start-up, so both are stale by the offset.
    """

    def activate(self, ctx: InjectionContext) -> None:
        angle = direction_rad(self, ctx)
        distance = self.parameters["displacement_m"]
        shift = distance * np.array((math.cos(angle), math.sin(angle), 0.0))
        model = ctx.cell.model
        for name in VISE_GEOMS:
            ctx.physics.override("geom_pos", name,
                                 tuple(model.geom(name).pos + shift))
        for name in VISE_BODIES:
            ctx.physics.override("body_pos", name,
                                 tuple(model.body(name).pos + shift))
        self.record.measurements.update(shift_x_m=float(shift[0]),
                                        shift_y_m=float(shift[1]))
        self.record.consequences.append(
            f"vise {distance * 1e3:.1f} mm from its calibrated position")
