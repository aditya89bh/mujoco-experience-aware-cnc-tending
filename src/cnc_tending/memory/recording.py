"""Recording recovery experiences from the existing recovery lifecycle.

``RecordingController`` is the Phase 5 ``RecoveryController`` with a tap
on its policy: each time the coordinator asks the policy for proposals,
the tap keeps the context it was given and how many events existed
then. Every event the coordinator adds until the next request belongs to
that decision: refused proposals (with the supervisor's reasons), then
the executed action with its measured result, or the escalation. The
state after an executed action is the context of the next decision, or
the observation taken as soon as the coordinator returns.

Recording happens after the coordinator has finished, never between
proposal and execution, so it cannot change what the robot does. The
frozen Phase 5 modules are not modified.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from cnc_tending.memory.action import represent
from cnc_tending.memory.experience import EpisodeRecord, RecoveryExperience
from cnc_tending.memory.identity import ExperienceIdentity
from cnc_tending.memory.outcome import EpisodeOutcome, from_result, rejected
from cnc_tending.memory.snapshot import after_action, snapshot
from cnc_tending.recovery.budgets import RecoveryBudget
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.controller import RecoveryController
from cnc_tending.recovery.execution import RecoveryEvent
from cnc_tending.recovery.policy import Proposal, RecoveryPolicy
from cnc_tending.recovery.safety import safety_context
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import StageRecord
from cnc_tending.tending.observations import observe


@dataclass
class Decision:
    """One policy request and the events that followed it."""

    context: RecoveryContext
    first_event: int
    events: list[RecoveryEvent] = field(default_factory=list)


class PolicyTap:
    """Passes proposals through unchanged and notes each decision context."""

    def __init__(self, policy: RecoveryPolicy) -> None:
        self.inner = policy
        self.name = policy.name
        self.decisions: list[Decision] = []
        self.event_count: Callable[[], int] = lambda: 0

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        self.decisions.append(Decision(context, self.event_count()))
        return self.inner.propose(context)


@dataclass
class EpisodeRecorder:
    """Builds experiences for one episode. ``sink`` (memory.persistence)
    stores them; without a sink they are only kept in ``experiences``."""

    episode_id: str
    controller_version: str
    config_fingerprint: str
    provenance: dict[str, str] = field(default_factory=dict)
    experiences: list[RecoveryExperience] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    attempts: int = 0
    episode: EpisodeRecord | None = None

    @property
    def finished(self) -> bool:
        return self.episode is not None

    def finish(self, terminal_category: str, cycle_time_s: float) -> EpisodeRecord:
        """Close the episode with its measured terminal verdict. The action
        outcomes already recorded are not changed: the episode outcome is a
        separate record linked by the episode identifier."""
        if self.episode is not None:
            raise RuntimeError("episode already finished")
        escalations = [e.outcome.escalation for e in self.experiences
                       if e.outcome.escalation]
        executed = sum(e.after is not None for e in self.experiences)
        self.episode = EpisodeRecord(EpisodeOutcome.from_terminal(
            self.episode_id, terminal_category, executed, cycle_time_s,
            escalations[-1] if escalations else ""), dict(self.provenance))
        return self.episode

    def _identity(self, sim_time_s: float) -> ExperienceIdentity:
        identity = ExperienceIdentity.create(self.episode_id, self.attempts,
                                             self.controller_version,
                                             self.config_fingerprint, sim_time_s)
        self.attempts += 1
        return identity

    def capture(self, decisions: list[Decision], stage: str, cell: CncCell) -> None:
        if self.finished:
            raise RuntimeError("episode already finished")
        final = after_action(stage, observe(cell), safety_context(cell))
        for index, decision in enumerate(decisions):
            before = snapshot(decision.context)
            for event in decision.events:
                action = represent(event.proposal)
                if event.result is None:
                    self.experiences.append(RecoveryExperience(
                        self._identity(before.time_s), before, action,
                        rejected(event.rejected), None, dict(self.provenance)))
                    continue
                later = decisions[index + 1].context if index + 1 < len(
                    decisions) else None
                after = final if later is None else snapshot(later)
                after = replace(after, stage=stage, failure_reason="", symptoms=())
                self.experiences.append(RecoveryExperience(
                    self._identity(before.time_s), before, action,
                    from_result(event.result, event.escalation), after,
                    dict(self.provenance)))


class RecordingController(RecoveryController):
    """A recovery handler that also records what recovery did."""

    def __init__(self, policy: RecoveryPolicy, recorder: EpisodeRecorder,
                 budget: RecoveryBudget | None = None) -> None:
        self.tap = PolicyTap(policy)
        super().__init__(self.tap, budget)
        self.tap.event_count = lambda: len(self.coordinator.events)
        self.recorder = recorder

    def on_failure(self, cell: CncCell, record: StageRecord) -> str | None:
        start = len(self.tap.decisions)
        resume = super().on_failure(cell, record)
        decisions = self.tap.decisions[start:]
        events = self.coordinator.events
        for i, decision in enumerate(decisions):
            end = decisions[i + 1].first_event if i + 1 < len(decisions) else len(
                events)
            decision.events = events[decision.first_event:end]
        try:
            self.recorder.capture(decisions, record.stage, cell)
        except Exception as exc:  # noqa: BLE001 - recording must never stop recovery
            self.recorder.errors.append(f"{type(exc).__name__}: {exc}")
        return resume
