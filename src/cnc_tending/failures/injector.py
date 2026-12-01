"""The failure injection interface.

An ``Injection`` implements one scenario against an ``InjectionContext``. It
activates once (``activate``), may act at every step while active
(``step``, returning True when finished), and must undo anything temporary
(``restore``). Scenario code uses ``ctx.physics`` (a ``PhysicsOps``) and the
cell's normal interfaces; it never edits controller state or verdicts.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from cnc_tending.failures.physics import PhysicsOps
from cnc_tending.failures.records import InjectionRecord
from cnc_tending.failures.streams import RandomStreams

if TYPE_CHECKING:
    from cnc_tending.tending.cnc import CncCell


@dataclass
class InjectionContext:
    cell: CncCell
    physics: PhysicsOps
    streams: RandomStreams
    part: str


@dataclass
class Injection:
    """Base class: a one-shot scenario with no ongoing action."""

    record: InjectionRecord
    parameters: dict[str, float] = field(default_factory=dict)
    options: dict[str, str] = field(default_factory=dict)

    def activate(self, ctx: InjectionContext) -> None:
        raise NotImplementedError

    def step(self, ctx: InjectionContext) -> bool:
        """Act during one simulation step; return True once finished."""
        return True

    def restore(self, ctx: InjectionContext) -> None:
        """Undo temporary changes (called once, however the episode ends)."""


DEFAULT_DURATION_S = 0.2


@dataclass
class TimedWrench(Injection):
    """A bounded-duration external force/torque on one body.

    Subclasses choose the body and the wrench at activation. The wrench is
    cleared when ``duration_s`` has elapsed or, at the latest, on restore.
    """

    body: str = "raw_workpiece"
    _end_s: float = field(default=0.0, init=False)

    def wrench(self, ctx: InjectionContext) -> tuple[Sequence[float], Sequence[float]]:
        raise NotImplementedError

    def activate(self, ctx: InjectionContext) -> None:
        force, torque = self.wrench(ctx)
        ctx.physics.apply_wrench(self.body, force, torque)
        self._end_s = ctx.physics.time_s + self.parameters.get(
            "duration_s", DEFAULT_DURATION_S)
        self.record.measurements.update(
            {f"force_{a}_n": float(v) for a, v in zip("xyz", force, strict=True)})

    def step(self, ctx: InjectionContext) -> bool:
        if ctx.physics.time_s + 1e-9 >= self._end_s:
            ctx.physics.clear_wrench(self.body)
            return True
        return False

    def restore(self, ctx: InjectionContext) -> None:
        ctx.physics.clear_wrench(self.body)
