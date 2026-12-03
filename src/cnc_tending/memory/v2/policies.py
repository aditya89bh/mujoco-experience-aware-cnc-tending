"""structured-memory-v2 and hybrid-memory-v2 (Phase 6B item 23).

Both implement the Phase 5 ``RecoveryPolicy`` interface on top of
reactive-v2 (the same shared capabilities, candidates and action space)
and only reorder its proposals:

1. **Retrieval** (``memory.v2.calibration.Retriever`` rules): hard
   compatibility (stage, observed condition, part control, machine state;
   part type except for machine-level recoveries; v2 parameter range),
   the v2 representation (stage-relevant, relative features), the
   calibrated similarity threshold. At a retry, evidence from experiences
   in the same retry position is preferred.
2. **Aggregation** of outcomes per action variant over independent
   configurations (``aggregation``).
3. **Evidence-aware ranking** with conservative estimators, negative
   evidence and parameter recommendations limited to offered values
   (``evidence``, ``parameters``).
4. **Ordering**: a supported recommendation goes first; discouraged
   options move after the others (never removed); escalation goes first
   only on strong negative evidence for every option; otherwise the
   reactive-v2 order is kept (abstention).

The hybrid variant scores similarity as a fusion of the structured
similarity and a *lexical* TF-IDF similarity of controller-visible
context descriptions (``memory.semantic``), gated by a structured floor.
It is lexical plus structured retrieval: no language model, no learned
embeddings and no vector database.

Memory is read once at construction (frozen during an episode), every
proposal still passes the independent safety supervisor, budgets and
repetition checks, and nothing about the injected failure is visible.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from cnc_tending.memory.experience import EpisodeRecord, RecoveryExperience
from cnc_tending.memory.ranking import chain_success
from cnc_tending.memory.semantic import LexicalIndex, describe_context
from cnc_tending.memory.snapshot import ObservationSnapshot, snapshot
from cnc_tending.memory.v2.aggregation import Neighbour, aggregate, episode_map
from cnc_tending.memory.v2.calibration import RetrievalConfig, Retriever
from cnc_tending.memory.v2.evidence import Verdict, retry_view
from cnc_tending.memory.v2.parameters import recommend
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.policy import Proposal, RecoveryPolicy
from cnc_tending.recovery.reactive import variant
from cnc_tending.recovery.v2.reactive import ReactivePolicyV2

TERMINAL = (A.ESCALATE, A.SAFE_STOP)
# Post-pilot remediation (v2r): primitives whose implementation changed in
# recovery v2. Evidence about them recorded with the v1 primitive says
# nothing about the v2 primitive and is excluded when ``exclude_stale``.
CHANGED_PRIMITIVES = frozenset({A.RETRY_GRASP.value})
CAPABILITY_TAG = "recovery-v2"


def stale(experience: RecoveryExperience) -> bool:
    return (experience.action.action in CHANGED_PRIMITIVES
            and experience.provenance.get("capabilities") != CAPABILITY_TAG)
DEFAULT_CONFIG = RetrievalConfig("v2-default")
LEXICAL_WEIGHT = 0.3
STRUCTURED_FLOOR = 0.3


def order_v2(offered: list[Proposal], verdict: Verdict) -> list[Proposal]:
    terminal = [p for p in offered if p.action in TERMINAL]
    movable = [p for p in offered if p.action not in TERMINAL]
    if verdict.escalate_first:
        return terminal + movable
    first = [p for p in movable if variant(p) == verdict.recommended]
    rest = [p for p in movable if p not in first
            and variant(p) not in verdict.discouraged]
    demoted = [p for p in movable if p not in first and variant(p)
               in verdict.discouraged]
    return first + rest + demoted + terminal


class StructuredMemoryPolicyV2:
    name = "structured-memory-v2"
    version = "structured-memory-v2"

    def __init__(self, experiences: Iterable[RecoveryExperience],
                 episodes: Iterable[EpisodeRecord] = (),
                 config: RetrievalConfig = DEFAULT_CONFIG,
                 fallback: RecoveryPolicy | None = None,
                 index: Mapping[str, str] | None = None,
                 exclude_stale: bool = False) -> None:
        given = list(experiences)
        self.corpus = [e for e in given if not (exclude_stale and stale(e))]
        self.excluded_stale = len(given) - len(self.corpus)
        if exclude_stale:
            self.version = f"{type(self).version}r"
        self.config = config
        self.fallback = fallback or ReactivePolicyV2()
        self.index = dict(index or {})
        self.episodes = episode_map(episodes)
        self.chain = chain_success(self.corpus)
        self.retriever = Retriever(self.corpus, config, self.index)
        self.traces: list[dict[str, Any]] = []

    def bind(self, coordinator: object) -> None:
        self._coordinator = coordinator

    def similarity(self, query: ObservationSnapshot, query_vector: Any,
                   experience: RecoveryExperience, vector: Any) -> float:
        return self.retriever.similarity(query_vector, vector, query.part_shape,
                                         experience.before.part_shape)

    def neighbours(self, query: ObservationSnapshot,
                   variants: set[str]) -> list[Neighbour]:
        qv = self.retriever.vector(query)
        found = []
        for e, _, vec in self.retriever.items:
            if e.action.variant not in variants or not self.retriever.compatible(
                    query, e):
                continue
            sim = self.similarity(query, qv, e, vec)
            if sim >= self.config.min_similarity:
                found.append(Neighbour(e, sim))
        return found

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        offered = list(self.fallback.propose(context))
        movable = [p for p in offered if p.action not in TERMINAL]
        trace: dict[str, Any] = {"stage": context.stage,
                                 "offered": [variant(p) for p in offered]}
        if not movable or not self.corpus:
            trace["reason"] = ("only stopping is on offer" if not movable
                               else "memory is empty")
            self.traces.append(trace)
            return offered
        query = snapshot(context)
        names = [variant(p) for p in movable]
        retry = any(h.stage == context.stage for h in context.history)
        near = retry_view(self.neighbours(query, set(names)), retry)
        stats = aggregate(near, self.episodes, self.index, self.chain)
        verdict = recommend(stats, names, names[0], self.config.min_support,
                            self.config.margin)
        proposed = order_v2(offered, verdict)
        trace.update({
            "condition": query.condition, "retry": retry, "neighbours": len(near),
            "reason": verdict.reason, "recommended": verdict.recommended,
            "discouraged": sorted(verdict.discouraged),
            "escalate_first": verdict.escalate_first,
            "abstained": verdict.abstains,
            "options": {v: [round(o.lower, 3), round(o.mean, 3), o.units]
                        for v, o in verdict.options.items()},
            "proposed": [variant(p) for p in proposed]})
        self.traces.append(trace)
        return proposed

    def decision_traces(self) -> list[dict[str, Any]]:
        return list(self.traces)


class HybridMemoryPolicyV2(StructuredMemoryPolicyV2):
    name = "hybrid-memory-v2"
    version = "hybrid-memory-v2"

    def __init__(self, *args: Any, lexical_weight: float = LEXICAL_WEIGHT,
                 floor: float = STRUCTURED_FLOOR, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.lexical_weight = lexical_weight
        self.floor = floor
        self.lexical = LexicalIndex({e.identity.experience_id:
                                     describe_context(e.before)
                                     for e in self.corpus})

    def similarity(self, query: ObservationSnapshot, query_vector: Any,
                   experience: RecoveryExperience, vector: Any) -> float:
        structured = super().similarity(query, query_vector, experience, vector)
        if structured < self.floor:
            return 0.0
        lexical = self.lexical.similarity(describe_context(query),
                                          experience.identity.experience_id)
        return (1 - self.lexical_weight) * structured + self.lexical_weight * lexical
