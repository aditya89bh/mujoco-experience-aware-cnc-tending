"""Bounded external disturbances (forces and torques on bodies).

Every disturbance is a real ``xfrc_applied`` wrench integrated by the
solver for a bounded duration; nothing sets positions or velocities.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from cnc_tending.failures.injector import InjectionContext, TimedWrench
from cnc_tending.failures.scenarios.setup import direction_rad


def horizontal(magnitude: float, angle: float) -> tuple[float, float, float]:
    return (magnitude * math.cos(angle), magnitude * math.sin(angle), 0.0)


class GraspPush(TimedWrench):
    """F05: a horizontal push on the part while the open fingers descend
    around it (the part is still free on the tray)."""

    def wrench(self, ctx: InjectionContext) -> tuple[Sequence[float], Sequence[float]]:
        force = horizontal(self.parameters["force_n"], direction_rad(self, ctx))
        self.record.consequences.append(
            f"{self.parameters['force_n']:.0f} N horizontal push on the part "
            "during grasp descent")
        return force, (0.0, 0.0, 0.0)
