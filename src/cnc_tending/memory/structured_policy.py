"""Structured-memory recovery policy.

The policy implements the Phase 5 ``RecoveryPolicy`` interface and uses
the same action space as the reactive policy: at every decision it takes
the reactive policy's own proposals (the shared candidates for the
observed condition, after the reactive repeat limits and ordering) and
only reorders them using remembered experience:

- with a confident recommendation, the recommended action goes first;
- actions discouraged by well-supported similar failures move to the end
  (before escalation); if every non-terminal action is discouraged,
  escalation goes first;
- otherwise (no, thin or ambiguous evidence) it abstains and keeps the
  reactive order.

It never adds an action the reactive policy would not offer, never
executes anything, and every proposal still passes the independent
safety supervisor, budgets and repetition checks in the coordinator.
Memory is read once when the policy is built and is not updated while it
decides (frozen memory).
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from cnc_tending.memory.compatibility import compatibility
from cnc_tending.memory.confidence import Assessment, assess
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.ranking import (
    ExperienceIndex,
    ScoredExperience,
    rank_actions,
    score_experiences,
)
from cnc_tending.memory.retrieval import RetrievalQuery, query_from_context
from cnc_tending.memory.trace import DecisionTrace, complete_traces, make_trace
from cnc_tending.memory.translation import adapt, translate
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.execution import RecoveryCoordinator
from cnc_tending.recovery.policy import Proposal, RecoveryPolicy
from cnc_tending.recovery.reactive import ReactivePolicy, variant

TERMINAL = (A.ESCALATE, A.SAFE_STOP)


@dataclass(frozen=True)
class MemorySettings:
    min_similarity: float = 0.5
    min_support: float = 2.0
    top_k: int = 10
    allow_cross_shape: bool = False


class StructuredMemoryPolicy:
    name = "structured-memory"
    version = "structured-memory-v1"

    def __init__(self, experiences: Iterable[RecoveryExperience],
                 settings: MemorySettings | None = None,
                 fallback: RecoveryPolicy | None = None) -> None:
        self.index = ExperienceIndex(experiences)
        self.settings = settings or MemorySettings()
        self.fallback = fallback or ReactivePolicy()
        self.fallbacks: list[str] = []      # why memory deferred, per decision
        self.notes: list[str] = []          # e.g. memory unavailable at start
        self.traces: list[DecisionTrace] = []
        # per decision: wall-clock latency (not in the deterministic trace),
        # store size, compatible and admitted experience counts
        self.retrieval_stats: list[dict[str, float]] = []

    def bind(self, coordinator: RecoveryCoordinator) -> None:
        """Let traces be completed with the coordinator's events."""
        self._coordinator = coordinator

    def _event_count(self) -> int:
        coordinator = getattr(self, "_coordinator", None)
        return 0 if coordinator is None else len(coordinator.events)

    def retrieve(self, context: RecoveryContext, offered: Sequence[Proposal]
                 ) -> tuple[RetrievalQuery, list[ScoredExperience], Assessment]:
        start = time.perf_counter()
        query = query_from_context(context, offered, self.index.normaliser)
        admitted = self.score(query)
        scored = admitted[:self.settings.top_k]
        verdict = assess(rank_actions(scored), self.settings.min_support)
        self.retrieval_stats.append({
            "latency_s": time.perf_counter() - start, "store_size": len(self.index),
            "compatible": sum(
                compatibility(query, e, self.settings.allow_cross_shape).ok
                for e in self.index.experiences),
            "admitted": len(admitted)})
        return query, scored, verdict

    def score(self, query: RetrievalQuery) -> list[ScoredExperience]:
        return score_experiences(query, self.index, self.settings.min_similarity,
                                 allow_cross_shape=self.settings.allow_cross_shape)

    def assess(self, context: RecoveryContext,
               offered: Sequence[Proposal]) -> Assessment:
        return self.retrieve(context, offered)[2]

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        offered = list(self.fallback.propose(context))
        first_event = self._event_count()
        movable = [p for p in offered if p.action not in TERMINAL]
        reason = ("only stopping is on offer" if not movable
                  else "memory is empty" if not len(self.index) else "")
        if reason:
            self.fallbacks.append(reason)
            self.traces.append(make_trace(None, [], None, [], offered, reason,
                                          context.stage, first_event))
            return offered
        query, scored, verdict = self.retrieve(context, offered)
        fallback = (f"{verdict.confidence.value}: {verdict.reason}"
                    if verdict.abstains else "")
        if fallback:
            self.fallbacks.append(fallback)
        adapted, notes = adapt(offered, verdict.considered, self.settings.min_support)
        proposed = order(adapted, verdict)
        self.traces.append(make_trace(query, scored, verdict, notes, proposed,
                                      fallback, context.stage, first_event))
        return proposed

    def decision_traces(self) -> list[dict[str, object]]:
        coordinator = getattr(self, "_coordinator", None)
        if coordinator is not None:
            complete_traces(self.traces, coordinator.events)
        return [trace.to_dict() for trace in self.traces]


def order(offered: list[Proposal], verdict: Assessment) -> list[Proposal]:
    """The reactive proposals reordered by a memory assessment."""
    if verdict.abstains:
        return offered
    terminal = [p for p in offered if p.action in TERMINAL]
    movable = [p for p in offered if p.action not in TERMINAL]
    avoid = {e.variant for e in verdict.discouraged}
    first: list[Proposal] = []
    if verdict.recommended is not None:
        chosen = translate(verdict.recommended, movable)
        first = [] if chosen is None else [chosen]
    taken = {variant(p) for p in first}
    rest = [p for p in movable if variant(p) not in taken and variant(p) not in avoid]
    demoted = [p for p in movable if variant(p) not in taken and variant(p) in avoid]
    if not first and not rest:
        return terminal + demoted          # every option failed before: escalate
    return first + rest + demoted + terminal
