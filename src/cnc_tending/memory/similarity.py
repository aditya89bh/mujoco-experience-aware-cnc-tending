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
