"""Similarity between a query and a stored experience.

Numerical physical similarity (this module's first half):

    d = sqrt( sum_i w_i (a_i - b_i)^2 / sum_i w_i )

over the features valid in both vectors, with a_i and b_i in normalised
units (feature value / physical scale, ``memory.normalization``), so
d = 1 means a typical difference of one physical scale per feature.
Similarity is exp(-d): 1 for identical states, 0.37 at one scale, 0.14
at two. Angles enter as sine/cosine pairs, so wraparound and part
symmetry are already handled by the features. If the features shared
by both sides carry less than ``MIN_COVERAGE`` of the query's weight,
the experience is not comparable and its similarity is 0.

Weights are versioned; changing them is a new version.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from cnc_tending.memory.normalization import NormalisedVector

WEIGHTS_VERSION = "v1"
# (feature-name prefix, weight). The arm configuration matters less than
# the part, grasp, contact and fixture state it produced.
WEIGHTS_V1: tuple[tuple[str, float], ...] = (
    ("robot.q", 0.25),
    ("robot.", 0.5),
    ("part.", 1.0),
    ("grasp.", 1.0),
    ("contact.", 1.0),
    ("fixture.", 1.0),
    ("machine.", 0.5),
)
WEIGHTS: dict[str, tuple[tuple[str, float], ...]] = {"v1": WEIGHTS_V1}
MIN_COVERAGE = 0.5


def weight(name: str, version: str = WEIGHTS_VERSION) -> float:
    for prefix, value in WEIGHTS[version]:
        if name.startswith(prefix):
            return value
    return 0.0


@dataclass(frozen=True)
class PhysicalSimilarity:
    similarity: float
    distance: float
    coverage: float


def physical_similarity(query: NormalisedVector, other: NormalisedVector,
                        version: str = WEIGHTS_VERSION) -> PhysicalSimilarity:
    total = shared = squared = 0.0
    for name, value in query.values.items():
        w = weight(name, version)
        if not query.valid.get(name) or w == 0.0:
            continue
        total += w
        if other.valid.get(name):
            shared += w
            squared += w * (value - other.values[name]) ** 2
    coverage = shared / total if total else 0.0
    if coverage < MIN_COVERAGE or shared == 0.0:
        return PhysicalSimilarity(0.0, math.inf, coverage)
    distance = math.sqrt(squared / shared)
    return PhysicalSimilarity(math.exp(-distance), distance, coverage)


def weights_table(version: str = WEIGHTS_VERSION) -> Mapping[str, float]:
    return dict(WEIGHTS[version])


# --- categorical and contextual similarity --------------------------------
# Hard rules (stage, observed condition, part control, machine state, part
# type, action on offer) are applied first by ``memory.compatibility``;
# what remains here are soft, graded matches between compatible contexts.

CATEGORICAL_WEIGHTS = {"symptoms": 0.4, "supports": 0.2, "vise": 0.2, "variant": 0.2}


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return 1.0 if not a and not b else len(a & b) / len(a | b)


def categorical_similarity(query_kinds: tuple[str, ...], query_supports: str,
                           query_vise: str, query_variants: tuple[str, ...],
                           kinds: tuple[str, ...], supports: str, vise: str,
                           variant: str) -> float:
    """Weighted agreement of symptom kinds (Jaccard), part supports, vise
    state, and whether the remembered parameters are exactly on offer."""
    parts = {"symptoms": jaccard(frozenset(query_kinds), frozenset(kinds)),
             "supports": float(query_supports == supports),
             "vise": float(query_vise == vise),
             "variant": float(variant in query_variants)}
    return sum(CATEGORICAL_WEIGHTS[k] * v for k, v in parts.items())


def contextual_similarity(physical: float, categorical: float) -> float:
    """Physical similarity, scaled down by up to half for categorical
    disagreement: categories refine, they never create similarity."""
    return physical * (0.5 + 0.5 * categorical)
