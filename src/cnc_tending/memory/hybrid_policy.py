"""Hybrid-memory recovery policy.

Identical to the structured-memory policy in everything but how
experiences are scored: the fused hybrid score (``memory.hybrid``,
fusion/1: structured physical-categorical similarity, lexical TF-IDF
similarity of context descriptions, and the external package's tag
score), gated by the hard compatibility filter and a physical floor.
Ranking, negative evidence, abstention, parameter adaptation, reactive
fallback and decision traces are shared with the structured policy.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.hybrid import PHYSICAL_FLOOR, HybridScorer, fused_scorer
from cnc_tending.memory.ranking import ScoredExperience
from cnc_tending.memory.retrieval import RetrievalQuery
from cnc_tending.memory.structured_policy import MemorySettings, StructuredMemoryPolicy
from cnc_tending.recovery.policy import RecoveryPolicy


class HybridMemoryPolicy(StructuredMemoryPolicy):
    name = "hybrid-memory"
    version = "hybrid-memory-v1"

    def __init__(self, experiences: Iterable[RecoveryExperience],
                 settings: MemorySettings | None = None,
                 fallback: RecoveryPolicy | None = None,
                 weights: Mapping[str, float] | None = None,
                 floor: float = PHYSICAL_FLOOR) -> None:
        super().__init__(experiences, settings, fallback)
        self.scorer: HybridScorer = fused_scorer(self.index.experiences, weights, floor)

    def score(self, query: RetrievalQuery) -> list[ScoredExperience]:
        return self.scorer.score_experiences(
            query, self.index, self.settings.min_similarity,
            self.settings.allow_cross_shape)
