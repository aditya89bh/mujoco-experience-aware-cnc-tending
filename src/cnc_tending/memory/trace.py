"""Decision traces: why a memory policy proposed what it proposed.

One trace per policy decision records the retrieval query (stage,
observed condition, symptoms, offered variants), the experiences that
counted and their similarities, the ranked evidence, the confidence
verdict, parameter adaptations, the proposal order, and the fallback
reason if memory deferred. Once the coordinator has acted, the trace is
completed with what it did: proposals the safety supervisor refused (and
why), the executed action and its measured outcome. Traces are plain
JSON-ready data and deterministic for a given store and episode.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from cnc_tending.memory.confidence import Assessment
from cnc_tending.memory.ranking import ScoredExperience
from cnc_tending.memory.retrieval import RetrievalQuery
from cnc_tending.recovery.execution import RecoveryEvent
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.reactive import variant


@dataclass
class DecisionTrace:
    stage: str
    condition: str
    symptoms: tuple[str, ...]
    offered: tuple[str, ...]
    candidates: tuple[tuple[str, float], ...]       # (experience id, similarity)
    evidence: tuple[tuple[str, float, float], ...]  # (variant, score, support)
    confidence: str
    reason: str
    adaptations: tuple[str, ...]
    proposed: tuple[str, ...]
    fallback: str
    first_event: int = 0
    refused: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)
    executed: str = ""
    outcome: str = ""

    def complete(self, events: list[RecoveryEvent]) -> None:
        for event in events:
            if event.result is None:
                self.refused.append((variant(event.proposal), event.rejected))
            else:
                self.executed = variant(event.proposal)
                self.outcome = event.result.status.value
                if event.escalation:
                    self.outcome += f" ({event.escalation})"

    def to_dict(self) -> dict[str, Any]:
        return {"stage": self.stage, "condition": self.condition,
                "symptoms": list(self.symptoms), "offered": list(self.offered),
                "candidates": [list(c) for c in self.candidates],
                "evidence": [list(e) for e in self.evidence],
                "confidence": self.confidence, "reason": self.reason,
                "adaptations": list(self.adaptations),
                "proposed": list(self.proposed), "fallback": self.fallback,
                "refused": [[v, list(r)] for v, r in self.refused],
                "executed": self.executed, "outcome": self.outcome}


def make_trace(query: RetrievalQuery | None, scored: list[ScoredExperience],
               verdict: Assessment | None, adaptations: list[str],
               proposed: list[Proposal], fallback: str, stage: str,
               first_event: int) -> DecisionTrace:
    return DecisionTrace(
        stage=stage,
        condition=query.condition if query else "",
        symptoms=query.symptom_kinds if query else (),
        offered=query.candidate_variants if query else (),
        candidates=tuple((s.experience.identity.experience_id, round(s.similarity, 6))
                         for s in scored),
        evidence=tuple((e.variant, round(e.score, 6), round(e.support, 6))
                       for e in (verdict.considered if verdict else ())),
        confidence=verdict.confidence.value if verdict else "none",
        reason=verdict.reason if verdict else fallback,
        adaptations=tuple(adaptations),
        proposed=tuple(variant(p) for p in proposed),
        fallback=fallback, first_event=first_event)


def complete_traces(traces: list[DecisionTrace], events: list[RecoveryEvent]) -> None:
    """Attach the coordinator's events to the decisions that caused them."""
    for i, trace in enumerate(traces):
        if trace.executed or trace.refused:
            continue
        end = traces[i + 1].first_event if i + 1 < len(traces) else len(events)
        trace.complete(events[trace.first_event:end])
