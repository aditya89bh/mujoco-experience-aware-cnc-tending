"""Injection lifecycle: scheduled is not the same as activated.

    scheduled -> armed -> active -> completed
        |          |
        |          +-> not_triggered   (episode ended before the trigger)
        +-> rejected                   (invalid or incompatible request)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class LifecycleState(StrEnum):
    SCHEDULED = "scheduled"
    ARMED = "armed"
    ACTIVE = "active"
    COMPLETED = "completed"
    NOT_TRIGGERED = "not_triggered"
    REJECTED = "rejected"


ALLOWED = {
    LifecycleState.SCHEDULED: {LifecycleState.ARMED, LifecycleState.REJECTED},
    LifecycleState.ARMED: {LifecycleState.ACTIVE, LifecycleState.NOT_TRIGGERED},
    LifecycleState.ACTIVE: {LifecycleState.COMPLETED},
    LifecycleState.COMPLETED: set(),
    LifecycleState.NOT_TRIGGERED: set(),
    LifecycleState.REJECTED: set(),
}
TERMINAL = frozenset({LifecycleState.COMPLETED, LifecycleState.NOT_TRIGGERED,
                      LifecycleState.REJECTED})


@dataclass
class Lifecycle:
    state: LifecycleState = LifecycleState.SCHEDULED
    history: list[tuple[float, str, str]] = field(default_factory=list)

    def move(self, target: LifecycleState, time_s: float, reason: str = "") -> None:
        if target not in ALLOWED[self.state]:
            raise ValueError(f"illegal lifecycle transition {self.state.value} -> "
                             f"{target.value}")
        self.history.append((time_s, target.value, reason))
        self.state = target

    @property
    def finished(self) -> bool:
        return self.state in TERMINAL

    @property
    def activated(self) -> bool:
        return any(state == LifecycleState.ACTIVE.value for _, state, _ in self.history)
