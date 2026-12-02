"""Outcome-aware ranking of remembered recovery actions.

Only compatible experiences (``memory.compatibility``) at or above the
minimum similarity count. Each one is evidence for its action variant,
weighted by its contextual similarity to the current situation:

    support   n = sum of similarities
    successes s = sum of similarities of verified attempts that let the
                  task resume (a local recovery success)
    score       = (s + 1) / (n + 2)

The score is the mean of a Beta(1, 1)-smoothed success rate: 0.5 with no
evidence, moving towards the observed rate as similar evidence
accumulates. It is a ranking score, not a calibrated probability.
Terminal actions (escalate, safe stop) are not ranked here.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from cnc_tending.memory.action import ActionRepresentation
from cnc_tending.memory.compatibility import compatibility
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.features import extract
from cnc_tending.memory.normalization import NormalisedVector, Normaliser, physical
from cnc_tending.memory.retrieval import RetrievalQuery
from cnc_tending.memory.similarity import (
    categorical_similarity,
    contextual_similarity,
    physical_similarity,
)

TERMINAL = frozenset({"escalate", "safe_stop"})
# Preparatory steps never resume the task by themselves (the reactive
# policy follows them with the action that does); they succeed when their
# own postcondition is verified.
PREPARATORY = frozenset({"reobserve", "stabilise"})


def chain_success(experiences: Iterable[RecoveryExperience]) -> dict[str, bool]:
    """Outcome of each experience, crediting a preparatory step with the
    recovery it enabled: a stabilise or measurement counts as successful if
    it was verified, or if a later attempt at the same stage of the same
    episode was a local success (the chain it started worked)."""
    items = list(experiences)
    later: dict[tuple[str, str], list[RecoveryExperience]] = {}
    for e in items:
        later.setdefault((e.identity.episode_id, e.before.stage), []).append(e)
    result = {}
    for e in items:
        ok = local_success(e)
        if not ok and e.action.action in PREPARATORY and e.after is not None:
            ok = any(o.identity.attempt_index > e.identity.attempt_index
                     and o.action.action not in PREPARATORY and local_success(o)
                     for o in later[(e.identity.episode_id, e.before.stage)])
        result[e.identity.experience_id] = ok
    return result


def local_success(experience: RecoveryExperience) -> bool:
    """A local recovery success: verified, the task resumed (or, for a
    preparatory step, its own postcondition held), and the recorded
    after-state confirms it (part under control, robot touching nothing).
    A record claiming success with an unsafe after-state is counted as a
    failure, whatever its outcome field says."""
    outcome, after = experience.outcome, experience.after
    safe_after = after is not None and after.part_control in (
        "held", "clamped", "supported") and after.robot_contacts == 0
    progressed = outcome.resumed or experience.action.action in PREPARATORY
    return outcome.verified and progressed and safe_after


@dataclass(frozen=True)
class ScoredExperience:
    experience: RecoveryExperience
    physical: float
    categorical: float
    similarity: float
    succeeded: bool | None = None    # chain-aware outcome from the index

    @property
    def success(self) -> bool:
        return (local_success(self.experience) if self.succeeded is None
                else self.succeeded)


@dataclass(frozen=True)
class ActionEvidence:
    variant: str
    action: ActionRepresentation
    support: float
    successes: float
    experience_ids: tuple[str, ...]

    @property
    def failures(self) -> float:
        return self.support - self.successes

    @property
    def score(self) -> float:
        return (self.successes + 1.0) / (self.support + 2.0)


class ExperienceIndex:
    """Loaded experiences with their normalised features computed once."""

    def __init__(self, experiences: Iterable[RecoveryExperience],
                 normaliser: Normaliser | None = None) -> None:
        self.normaliser = normaliser or physical()
        self.experiences = tuple(experiences)
        self._vectors = {e.identity.experience_id: self.normaliser.normalise(
            extract(e.before)) for e in self.experiences}
        self._success = chain_success(self.experiences)

    def success(self, experience: RecoveryExperience) -> bool:
        key = experience.identity.experience_id
        return self._success.get(key, local_success(experience))

    def vector(self, experience: RecoveryExperience) -> NormalisedVector:
        key = experience.identity.experience_id
        if key not in self._vectors:
            self._vectors[key] = self.normaliser.normalise(extract(experience.before))
        return self._vectors[key]

    def __len__(self) -> int:
        return len(self.experiences)


def score_experiences(query: RetrievalQuery,
                      experiences: Iterable[RecoveryExperience] | ExperienceIndex,
                      min_similarity: float, normaliser: Normaliser | None = None,
                      allow_cross_shape: bool = False) -> list[ScoredExperience]:
    index = experiences if isinstance(experiences, ExperienceIndex) else (
        ExperienceIndex(experiences, normaliser))
    scored = []
    supports = ",".join(sorted(query.snapshot.part_supports)) or "none"
    for experience in index.experiences:
        if not compatibility(query, experience, allow_cross_shape).ok:
            continue
        before = experience.before
        phys = physical_similarity(query.normalised, index.vector(experience)
                                   ).similarity
        cat = categorical_similarity(
            query.symptom_kinds, supports, query.vise_state, query.candidate_variants,
            before.symptom_kinds, ",".join(sorted(before.part_supports)) or "none",
            before.vise_state, experience.action.variant)
        similarity = contextual_similarity(phys, cat)
        if similarity >= min_similarity:
            scored.append(ScoredExperience(experience, phys, cat, similarity,
                                           index.success(experience)))
    return sorted(scored, key=lambda s: (-s.similarity,
                                         s.experience.identity.experience_id))


def rank_actions(scored: Iterable[ScoredExperience]) -> list[ActionEvidence]:
    groups: dict[str, list[ScoredExperience]] = {}
    for item in scored:
        if item.experience.action.action not in TERMINAL:
            groups.setdefault(item.experience.action.variant, []).append(item)
    evidence = [ActionEvidence(
        variant, items[0].experience.action,
        round(sum(i.similarity for i in items), 9),
        round(sum(i.similarity for i in items if i.success), 9),
        tuple(i.experience.identity.experience_id for i in items))
        for variant, items in groups.items()]
    return sorted(evidence, key=lambda e: (-e.score, -e.support, e.variant))


# --- negative experience ---------------------------------------------------

DISCOURAGE_BELOW = 0.35     # ranking score below which failures dominate


def discouraged(evidence: ActionEvidence, min_support: float) -> bool:
    """Similar failures outweigh successes, with enough similar evidence.

    One failed attempt is never enough: the summed similarity of the
    evidence must reach ``min_support`` (a single perfectly similar
    failure contributes 1.0, and ``min_support`` is at least 2 in the
    default configuration). A discouraged action is demoted, not
    forbidden; whether skipping it entirely is justified is decided by the
    policy, and the safety supervisor still checks whatever is proposed.
    """
    return evidence.support >= min_support and evidence.score < DISCOURAGE_BELOW


def split_by_evidence(ranked: list[ActionEvidence], min_support: float
                      ) -> tuple[list[ActionEvidence], list[ActionEvidence]]:
    """(usable, discouraged), each keeping its ranked order."""
    usable = [e for e in ranked if not discouraged(e, min_support)]
    return usable, [e for e in ranked if discouraged(e, min_support)]
