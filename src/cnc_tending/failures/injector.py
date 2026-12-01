"""The failure injection interface.

An ``Injection`` implements one scenario against an ``InjectionContext``. It
activates once (``activate``), may act at every step while active
(``step``, returning True when finished), and must undo anything temporary
(``restore``). Scenario code uses ``ctx.physics`` (a ``PhysicsOps``) and the
cell's normal interfaces; it never edits controller state or verdicts.
"""

from __future__ import annotations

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

    def activate(self, ctx: InjectionContext) -> None:
        raise NotImplementedError

    def step(self, ctx: InjectionContext) -> bool:
        """Act during one simulation step; return True once finished."""
        return True

    def restore(self, ctx: InjectionContext) -> None:
        """Undo temporary changes (called once, however the episode ends)."""
