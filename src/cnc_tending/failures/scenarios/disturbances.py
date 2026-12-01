"""Bounded external disturbances (forces and torques on bodies).

Every disturbance is a real ``xfrc_applied`` wrench integrated by the
solver for a bounded duration; nothing sets positions or velocities.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from cnc_tending.failures.injector import Injection, InjectionContext, TimedWrench
from cnc_tending.failures.scenarios.setup import direction_rad
from cnc_tending.failures.streams import FAILURE_PARAMETERS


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


class TransportPull(TimedWrench):
    """F06: a downward load on the held part while it is carried."""

    def wrench(self, ctx: InjectionContext) -> tuple[Sequence[float], Sequence[float]]:
        force = self.parameters["force_n"]
        self.record.consequences.append(
            f"{force:.0f} N downward load on the held part during transport")
        return (0.0, 0.0, -force), (0.0, 0.0, 0.0)


TARGETS = {"raw_workpiece": "raw_workpiece", "hand": "hand"}


class ExternalDisturbance(TimedWrench):
    """F14: a bounded horizontal force on the part or the robot's hand."""

    def wrench(self, ctx: InjectionContext) -> tuple[Sequence[float], Sequence[float]]:
        self.body = TARGETS[self.options.get("target", "raw_workpiece")]
        force = horizontal(self.parameters["force_n"], direction_rad(self, ctx))
        self.record.consequences.append(
            f"{self.parameters['force_n']:.0f} N horizontal force on {self.body}")
        return force, (0.0, 0.0, 0.0)


def sign(injection: Injection, ctx: InjectionContext) -> float:
    """+1 or -1 from the failure parameter stream, recorded."""
    value = 1.0 if ctx.streams.stream(FAILURE_PARAMETERS).uniform() < 0.5 else -1.0
    injection.record.measurements["sign"] = value
    return value


class InsertTwist(TimedWrench):
    """F10: a twist about the vertical axis on the held part as it is
    lowered into the vise (billet and irregular part)."""

    def wrench(self, ctx: InjectionContext) -> tuple[Sequence[float], Sequence[float]]:
        torque = sign(self, ctx) * self.parameters["torque_nm"]
        self.record.measurements["torque_z_nm"] = torque
        self.record.consequences.append(
            f"{abs(torque):.2f} N m twist on the part during insertion")
        return (0.0, 0.0, 0.0), (0.0, 0.0, torque)


class ClampingPush(TimedWrench):
    """F12: a push along the jaw faces on the seated part while the vise
    closes, before the clamp holds it."""

    def wrench(self, ctx: InjectionContext) -> tuple[Sequence[float], Sequence[float]]:
        force = sign(self, ctx) * self.parameters["force_n"]
        self.record.consequences.append(
            f"{abs(force):.0f} N push along the jaws while clamping")
        return (force, 0.0, 0.0), (0.0, 0.0, 0.0)
