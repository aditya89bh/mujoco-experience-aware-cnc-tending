"""Machine-side faults (F11, F13, F15, F16).

Faults act on the machine's physical actuators or its own status signals,
never on the controller's state, verdicts or interlocks.
"""

from __future__ import annotations

from cnc_tending.failures.injector import Injection, InjectionContext

JAW_ACTUATOR = "jaw_position"
DOOR_GEOM = "door_panel"
BLOCK_GEOM = "fault_door_block"
BLOCK_HALF_M = 0.02


class WeakClamp(Injection):
    """F11: the vise delivers only a fraction of its rated clamp force (for
    example low hydraulic pressure). The jaw actuator's force limit drops;
    the machine and the robot still judge clamping against the rating."""

    def activate(self, ctx: InjectionContext) -> None:
        rated = ctx.cell.machine.rated_clamp_force_n
        force = self.parameters["force_fraction"] * rated
        ctx.physics.override("actuator_forcerange", JAW_ACTUATOR, (-force, force))
        self.record.measurements.update(rated_force_n=rated, available_force_n=force)
        self.record.consequences.append(
            f"vise delivers {force:.0f} N of its rated {rated:.0f} N")


class DoorBlock(Injection):
    """F13: an object jammed in the door's travel stops it partway open.

    A static block (a parked prop) sits in the door's sliding path so that
    the door's leading edge meets it after ``blocked_at_m`` of travel. The
    door is force-limited, so it stalls against the block.
    """

    def activate(self, ctx: InjectionContext) -> None:
        model, data = ctx.cell.model, ctx.cell.data
        door = model.geom(DOOR_GEOM).id
        blocked_at = self.parameters["blocked_at_m"]
        centre = data.geom_xpos[door]
        size = model.geom_size[door]
        edge = float(centre[0] + size[0])  # leading edge when closed (+x opens)
        half = (BLOCK_HALF_M, float(size[1]), BLOCK_HALF_M)
        position = (edge + blocked_at + half[0], float(centre[1]), float(centre[2]))
        ctx.physics.place_box(BLOCK_GEOM, position, half)
        self.record.measurements.update(blocked_at_m=blocked_at,
                                        block_x_m=position[0])
        self.record.consequences.append(
            f"door blocked after {blocked_at * 1e3:.0f} mm of travel")

