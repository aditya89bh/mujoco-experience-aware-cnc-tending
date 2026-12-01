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


def _top(ctx: InjectionContext, geom: str) -> float:
    model, data = ctx.cell.model, ctx.cell.data
    index = model.geom(geom).id
    return float(data.geom_xpos[index][2] + model.geom_size[index][2])


class ApproachObstacle(Injection):
    """F08: a box left on the machine bed in the entry corridor.

    It stands between the door and the fixture, centred under the path the
    held part takes into the machine; its size sets how far it reaches up
    into that path. The planning model keeps the prop parked, so the
    obstacle is unknown to the planner.
    """

    def activate(self, ctx: InjectionContext) -> None:
        model, data = ctx.cell.model, ctx.cell.data
        half = self.parameters["half_size_m"]
        door = model.geom("door_panel").id
        front = model.geom("fixture_base").id
        door_face = data.geom_xpos[door][1] + model.geom_size[door][1]
        fixture_face = data.geom_xpos[front][1] - model.geom_size[front][1]
        centre = (float(data.geom_xpos[front][0]), (door_face + fixture_face) / 2,
                  _top(ctx, "machine_base") + half)
        ctx.physics.place_box("fault_obstacle", centre, (half, half, half))
        self.record.measurements.update(obstacle_top_z_m=centre[2] + half,
                                        obstacle_y_m=centre[1])
        self.record.consequences.append(
            f"{2 * half * 1e3:.0f} mm box on the machine bed in the entry path")


class FixtureDebris(Injection):
    """F09: a chip of debris on the fixture base under the part's seat.

    A 20 mm square flake of the severity thickness lies under one side of
    the seat, so a part set down there rests on it instead of on the base.
    """

    def activate(self, ctx: InjectionContext) -> None:
        cell = ctx.cell
        thickness = self.parameters["debris_height_m"]
        seat = cell.part_target(clamped=False)
        extent_x = float(cell.robot.part_extents()[0])
        centre = (float(seat[0]) + extent_x / 4, float(seat[1]),
                  _top(ctx, "fixture_base") + thickness / 2)
        ctx.physics.place_box("fault_debris", centre, (0.01, 0.01, thickness / 2))
        self.record.measurements.update(debris_x_m=centre[0], debris_y_m=centre[1],
                                        debris_height_m=thickness)
        self.record.consequences.append(
            f"{thickness * 1e3:.1f} mm debris on the fixture base under the seat")
