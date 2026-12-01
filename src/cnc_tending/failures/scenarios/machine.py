"""Machine-side faults (F11, F13, F15, F16).

Faults act on the machine's physical actuators or its own status signals,
never on the controller's state, verdicts or interlocks.
"""

from __future__ import annotations

from cnc_tending.failures.injector import Injection, InjectionContext

JAW_ACTUATOR = "jaw_position"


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
