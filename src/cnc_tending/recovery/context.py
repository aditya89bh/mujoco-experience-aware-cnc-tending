"""Recovery context: what the recovery controller knows when it decides.

Built only from the controller-visible ``Observation``, the symptoms the
episode's own reports and observations evidence, the actions already
taken in this episode, and the remaining budgets. It has no field for a
failure identifier, cause, severity or injection time, and nothing in it
persists beyond the episode.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cnc_tending.failures.symptoms import Symptom, SymptomKind
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.safety import SafetyContext, safety_context
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.observations import Observation, observe


@dataclass(frozen=True)
class HistoryEntry:
    """One recovery action already taken in this episode."""

    action: RecoveryAction
    stage: str
    verified: bool
    reason: str = ""
    key: str = ""        # the action variant (action and parameters)


@dataclass(frozen=True)
class RecoveryContext:
    stage: str                       # the task stage that failed
    failure_reason: str              # the stage's own failure report
    symptoms: tuple[Symptom, ...]
    observation: Observation
    history: tuple[HistoryEntry, ...] = ()
    attempts_left: int = 0
    time_left_s: float = 0.0
    safety: SafetyContext | None = None   # measured, see recovery.safety

    # --- derived, controller-visible facts --------------------------------------
    @property
    def symptom_kinds(self) -> frozenset[SymptomKind]:
        return frozenset(s.kind for s in self.symptoms)

    @property
    def holding(self) -> bool:
        return min(self.observation.finger_forces_n) > 0.0

    @property
    def touching_part(self) -> bool:
        return max(self.observation.finger_forces_n) > 0.0

    def part_on(self, support: str) -> bool:
        return support in self.observation.part_supports

    @property
    def machine_state(self) -> str:
        return self.observation.machine_state

    def attempts(self, action: RecoveryAction, stage: str | None = None) -> int:
        return sum(entry.action is action and (stage is None or entry.stage == stage)
                   for entry in self.history)


@dataclass
class EpisodeHistory:
    """Recovery actions taken in the current episode only."""

    entries: list[HistoryEntry] = field(default_factory=list)

    def record(self, entry: HistoryEntry) -> None:
        self.entries.append(entry)

    def snapshot(self) -> tuple[HistoryEntry, ...]:
        return tuple(self.entries)


def build_context(cell: CncCell, stage: str, failure_reason: str,
                  symptoms: tuple[Symptom, ...], history: EpisodeHistory,
                  attempts_left: int, time_left_s: float) -> RecoveryContext:
    return RecoveryContext(stage, failure_reason, symptoms, observe(cell),
                           history.snapshot(), attempts_left, time_left_s,
                           safety_context(cell))
