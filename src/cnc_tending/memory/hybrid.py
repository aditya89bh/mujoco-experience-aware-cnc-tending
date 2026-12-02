"""Hybrid retrieval: several similarity components, fused.

Components, each scoring a compatible experience against a query in
[0, 1]:

- ``structured``: physical similarity refined by categorical agreement
  (``memory.similarity``), the score the structured-memory policy uses;
- ``tags``: the external package's tag Jaccard score
  (``robot_experience_memory.retrieval.tag_similarity_score``) over
  context tags (stage, observed condition, symptom kinds, supports, vise,
  part control);
- ``lexical``: text similarity between deterministic descriptions of the
  two contexts (``memory.semantic``), added in a later step.

The hard compatibility filter runs before any component; no component
can admit an experience that the filter excluded.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from robot_experience_memory.retrieval import RetrievalQuery as UpstreamQuery
from robot_experience_memory.retrieval import tag_similarity_score

from cnc_tending.memory.adapter import to_bundle
from cnc_tending.memory.compatibility import compatibility
from cnc_tending.memory.contracts import MemoryEntry
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.ranking import ExperienceIndex, ScoredExperience
from cnc_tending.memory.retrieval import RetrievalQuery
from cnc_tending.memory.semantic import LexicalIndex, describe_context
from cnc_tending.memory.similarity import (
    categorical_similarity,
    contextual_similarity,
    physical_similarity,
)
from cnc_tending.memory.snapshot import ObservationSnapshot

Component = Callable[[RetrievalQuery, RecoveryExperience, ExperienceIndex], float]


def context_tags(snapshot: ObservationSnapshot) -> tuple[str, ...]:
    tags = [f"stage:{snapshot.stage}", f"condition:{snapshot.condition}",
            f"vise:{snapshot.vise_state}", f"control:{snapshot.part_control}",
            *[f"symptom:{k}" for k in snapshot.symptom_kinds],
            *[f"support:{s}" for s in snapshot.part_supports]]
    return tuple(dict.fromkeys(tags))


def structured_component(query: RetrievalQuery, experience: RecoveryExperience,
                         index: ExperienceIndex) -> float:
    before = experience.before
    physical = physical_similarity(query.normalised,
                                   index.vector(experience)).similarity
    categorical = categorical_similarity(
        query.symptom_kinds, ",".join(sorted(query.snapshot.part_supports)) or "none",
        query.vise_state, query.candidate_variants, before.symptom_kinds,
        ",".join(sorted(before.part_supports)) or "none", before.vise_state,
        experience.action.variant)
    return contextual_similarity(physical, categorical)


def tag_component(query: RetrievalQuery, experience: RecoveryExperience,
                  index: ExperienceIndex) -> float:
    """The external package's tag Jaccard score on context tags."""
    entry = MemoryEntry(experience.identity.experience_id, "context", "context", True,
                        "context", context_tags(experience.before))
    # the adapter stores the entry kind as a tag too; match it on both sides
    upstream = UpstreamQuery(tags=("context", *context_tags(query.snapshot)))
    return float(tag_similarity_score(upstream, to_bundle(entry)))


FUSION_VERSION = "fusion/1"
FUSION_WEIGHTS_V1 = {"structured": 0.6, "lexical": 0.25, "tags": 0.15}
PHYSICAL_FLOOR = 0.3      # below this structured score, nothing else counts


@dataclass(frozen=True)
class HybridScorer:
    """Weighted mean of component scores, applied only to experiences that
    passed the hard compatibility filter *and* whose structured (physical)
    score reaches ``floor``: lexical or tag agreement can raise or lower
    the rank of physically similar experiences, never admit a physically
    dissimilar one."""

    components: Mapping[str, Component]
    weights: Mapping[str, float]
    floor: float = 0.0
    gate: str = "structured"

    def __post_init__(self) -> None:
        if set(self.components) != set(self.weights):
            raise ValueError("every component needs a weight")
        if any(w < 0 for w in self.weights.values()) or not sum(
                self.weights.values()) > 0:
            raise ValueError("weights must be non-negative with a positive sum")

    def scores(self, query: RetrievalQuery, experience: RecoveryExperience,
               index: ExperienceIndex) -> dict[str, float]:
        return {name: component(query, experience, index)
                for name, component in sorted(self.components.items())}

    def fuse(self, scores: Mapping[str, float]) -> float:
        total = sum(self.weights.values())
        return sum(self.weights[n] * scores[n] for n in scores) / total

    def score_experiences(self, query: RetrievalQuery, index: ExperienceIndex,
                          min_similarity: float, allow_cross_shape: bool = False
                          ) -> list[ScoredExperience]:
        scored = []
        for experience in index.experiences:
            if not compatibility(query, experience, allow_cross_shape).ok:
                continue
            parts = self.scores(query, experience, index)
            if self.gate in parts and parts[self.gate] < self.floor:
                continue
            similarity = self.fuse(parts)
            if similarity >= min_similarity:
                scored.append(ScoredExperience(experience, parts.get("structured", 0.0),
                                               parts.get("tags", 0.0), similarity,
                                               index.success(experience)))
        return sorted(scored, key=lambda s: (-s.similarity,
                                             s.experience.identity.experience_id))


def lexical_component(lexical: LexicalIndex) -> Component:
    """Lexical similarity of the two context descriptions (``memory.semantic``)."""
    def score(query: RetrievalQuery, experience: RecoveryExperience,
              index: ExperienceIndex) -> float:
        return lexical.similarity(describe_context(query.snapshot),
                                  experience.identity.experience_id)
    return score


def lexical_index(experiences: tuple[RecoveryExperience, ...]) -> LexicalIndex:
    return LexicalIndex({e.identity.experience_id: describe_context(e.before)
                         for e in experiences})


def fused_scorer(experiences: tuple[RecoveryExperience, ...],
                 weights: Mapping[str, float] | None = None,
                 floor: float = PHYSICAL_FLOOR) -> HybridScorer:
    """The versioned hybrid scorer (fusion/1) for a memory corpus."""
    return HybridScorer({"structured": structured_component,
                         "lexical": lexical_component(lexical_index(experiences)),
                         "tags": tag_component},
                        dict(weights or FUSION_WEIGHTS_V1), floor)
