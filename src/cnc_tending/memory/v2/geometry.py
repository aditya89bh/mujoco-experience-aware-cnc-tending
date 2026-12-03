"""Geometry- and symmetry-aware compatibility and similarity (geometry/2).

Version 1 never lets evidence cross part types (unless a global switch
allows every crossing). Version 2 keeps that rule wherever the part's
geometry decides what an action does (grasp, transport, fixture stages)
and relaxes it only for machine-level recoveries (door, readiness,
machining), where the action acts on the machine and the part type is
incidental. Cross-shape evidence is still discounted by a fixed factor.

Symmetry: part yaw features are already reduced by the part's symmetry
(billet 90 degrees, cylinder none, irregular 360 degrees). For a
cylinder, whose yaw is unobservable, the yaw features are invalid, and
v2 excludes them from the coverage denominator instead of counting the
cylinder as "less comparable".

Parameter bounds follow the v2 grid (``recovery.v2.parameters``), which
lies inside the validated v1 range.
"""

from __future__ import annotations

import math

from cnc_tending.memory.action import ActionRepresentation
from cnc_tending.memory.compatibility import Compatibility
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.normalization import NormalisedVector
from cnc_tending.memory.retrieval import RetrievalQuery
from cnc_tending.memory.similarity import PhysicalSimilarity
from cnc_tending.memory.v2.features import group
from cnc_tending.recovery.v2.parameters import PARAMETER_BOUNDS_V2

GEOMETRY_VERSION = "geometry/2"
SHAPE_INDEPENDENT_GROUPS = frozenset({"machine"})
CROSS_SHAPE_FACTOR = 0.8
MIN_COVERAGE_V2 = 0.5
YAW_FEATURES = ("part.yaw_", "part.rel_tcp_yaw_")


def parameters_valid_v2(action: ActionRepresentation) -> bool:
    for name, value in action.parameters:
        if name in PARAMETER_BOUNDS_V2 and isinstance(value, float):
            low, high = PARAMETER_BOUNDS_V2[name]
            if not low - 1e-9 <= value <= high + 1e-9:
                return False
    return True


def cross_shape_allowed(stage: str) -> bool:
    return group(stage) in SHAPE_INDEPENDENT_GROUPS


def compatibility_v2(query: RetrievalQuery,
                     experience: RecoveryExperience) -> Compatibility:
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
    if before.part_shape != query.part_shape and not cross_shape_allowed(query.stage):
        reasons.append(f"part {before.part_shape} != {query.part_shape}")
    if experience.action.action not in {c.action for c in query.candidates}:
        reasons.append(f"action {experience.action.action} not on offer")
    if not parameters_valid_v2(experience.action):
        reasons.append("parameters outside their validated range")
    return Compatibility(not reasons, tuple(reasons))


def shape_factor(query_shape: str, other_shape: str) -> float:
    return 1.0 if query_shape == other_shape else CROSS_SHAPE_FACTOR


def physical_similarity_v2(query: NormalisedVector, other: NormalisedVector,
                           weights: dict[str, float] | None = None
                           ) -> PhysicalSimilarity:
    """exp(-d) over shared valid features, as v1, with per-feature weights
    (default 1) and coverage measured against the features the query can
    observe at all (unobservable yaw of a symmetric part is not missing)."""
    w_of = weights or {}
    total = shared = squared = 0.0
    for name, value in query.values.items():
        if not query.valid.get(name):
            continue
        w = w_of.get(name, 1.0)
        if w == 0.0:
            continue
        total += w
        if other.valid.get(name):
            shared += w
            squared += w * (value - other.values[name]) ** 2
    coverage = shared / total if total else 0.0
    if coverage < MIN_COVERAGE_V2 or shared == 0.0:
        return PhysicalSimilarity(0.0, math.inf, coverage)
    distance = math.sqrt(squared / shared)
    return PhysicalSimilarity(math.exp(-distance), distance, coverage)
