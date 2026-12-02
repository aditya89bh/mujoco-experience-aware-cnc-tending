"""Hard compatibility: which stored experiences may count as evidence.

These are rules, not scores. An experience that fails any of them is
excluded before similarity is computed, however similar it looks or
reads: a different stage, observed condition, part control, machine
state or part type changes what an action does physically, and an
action that is not on offer now (or whose parameters are outside their
validated range) cannot be recommended. Refused proposals say nothing
about whether an action works, so they are not evidence either.
"""

from __future__ import annotations

from dataclasses import dataclass

from cnc_tending.memory.action import ActionRepresentation
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.retrieval import RetrievalQuery
from cnc_tending.recovery.fixture import ENTRY_RAISES_M

# Validated parameter ranges (Phase 5 primitives); anything else is invalid.
PARAMETER_BOUNDS: dict[str, tuple[float, float]] = {
    "raise_m": (min(ENTRY_RAISES_M), max(ENTRY_RAISES_M)),
}


@dataclass(frozen=True)
class Compatibility:
    ok: bool
    reasons: tuple[str, ...] = ()


def parameters_valid(action: ActionRepresentation) -> bool:
    for name, value in action.parameters:
        if name in PARAMETER_BOUNDS and isinstance(value, float):
            low, high = PARAMETER_BOUNDS[name]
            if not low - 1e-9 <= value <= high + 1e-9:
                return False
    return True


def compatibility(query: RetrievalQuery, experience: RecoveryExperience,
                  allow_cross_shape: bool = False) -> Compatibility:
    before = experience.before
    reasons = []
    if experience.after is None:
        reasons.append("refused proposal: no evidence about the action's effect")
    if before.stage != query.stage:
        reasons.append(f"stage {before.stage} != {query.stage}")
    if not query.condition or before.condition != query.condition:
        reasons.append(f"condition {before.condition or '?'} != "
                       f"{query.condition or '?'}")
    if before.part_control != query.part_control:
        reasons.append(f"part control {before.part_control} != {query.part_control}")
    if before.machine_state != query.machine_state:
        reasons.append(f"machine {before.machine_state} != {query.machine_state}")
    if not allow_cross_shape and before.part_shape != query.part_shape:
        reasons.append(f"part {before.part_shape} != {query.part_shape}")
    offered = {c.action for c in query.candidates}
    if experience.action.action not in offered:
        reasons.append(f"action {experience.action.action} not on offer")
    if not parameters_valid(experience.action):
        reasons.append("parameters outside their validated range")
    return Compatibility(not reasons, tuple(reasons))


def compatible_experiences(query: RetrievalQuery,
                           experiences: list[RecoveryExperience],
                           allow_cross_shape: bool = False
                           ) -> list[RecoveryExperience]:
    return [e for e in experiences
            if compatibility(query, e, allow_cross_shape).ok]
