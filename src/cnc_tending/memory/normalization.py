"""Feature normalisation.

The default normaliser divides each feature by a fixed, physically
meaningful scale: the size of a change that matters for recovery in
this cell (5 cm of part position, 20 N of finger force, 2 mm of seating
error ...). Fixed scales use no data at all, so they cannot leak
evaluation data. A fitted normaliser is also available; it refuses data
from anything but the development and memory-population partitions, and
records where its scales came from.

Angles enter as sine and cosine pairs (see ``memory.features``), so a
difference across the +-pi wrap is small, as it should be. Missing
values are never imputed: each normalised vector keeps its validity
mask, and distances use only features valid on both sides.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from cnc_tending.memory.features import FeatureVector

NORMALISATION_VERSION = "physical-scales/1"
FIT_PARTITIONS = frozenset({"development", "population"})

# (feature-name prefix or exact name, scale in the feature's SI unit)
PHYSICAL_SCALES: tuple[tuple[str, float], ...] = (
    ("robot.q", 0.5),                 # rad
    ("robot.tcp_yaw", 1.0),           # unit circle
    ("robot.tcp_", 0.05),             # m
    ("robot.tracking_error_m", 0.01),
    ("part.extent_", 0.02),
    ("part.rel_tcp_yaw", 1.0),
    ("part.rel_tcp_", 0.02),
    ("part.yaw_", 1.0),
    ("part.tilt_rad", 0.1),
    ("part.on_fixture_base", 1.0),
    ("part.", 0.05),                  # part x, y, z
    ("grasp.left_contact", 1.0),
    ("grasp.right_contact", 1.0),
    ("grasp.left_force_n", 20.0),
    ("grasp.right_force_n", 20.0),
    ("grasp.separation_m", 0.02),
    ("grasp.width_error_m", 0.005),
    ("grasp.stability", 1.0),
    ("grasp.", 0.005),                # slip, push
    ("contact.robot_contacts", 1.0),
    ("contact.depth_m", 0.001),
    ("machine.door_position_m", 0.1),
    ("machine.machined_s", 5.0),
    ("machine.robot_inside", 1.0),
    ("fixture.clamp_fraction", 0.25),
    ("fixture.seating_error_m", 0.002),
    ("fixture.seated", 1.0),
    ("fixture.", 50.0),               # jaw forces
)


def physical_scale(name: str) -> float:
    for prefix, scale in PHYSICAL_SCALES:
        if name == prefix or name.startswith(prefix):
            return scale
    raise KeyError(f"no physical scale for feature {name!r}")


@dataclass(frozen=True)
class NormalisedVector:
    values: Mapping[str, float]
    valid: Mapping[str, bool]
    categories: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Normaliser:
    version: str
    scales: Mapping[str, float]
    source: str = "fixed physical scales"

    def __post_init__(self) -> None:
        if any(not (math.isfinite(s) and s > 0) for s in self.scales.values()):
            raise ValueError("scales must be positive and finite")

    def scale(self, name: str) -> float:
        return self.scales.get(name) or physical_scale(name)

    def normalise(self, features: FeatureVector) -> NormalisedVector:
        return NormalisedVector(
            {name: value / self.scale(name) for name, value in features.values.items()},
            dict(features.valid), dict(features.categories))


def physical() -> Normaliser:
    return Normaliser(NORMALISATION_VERSION, {})


def fit(vectors: Iterable[FeatureVector], partition: str,
        floor_fraction: float = 0.1) -> Normaliser:
    """Robust scales (1.4826 x median absolute deviation) from population or
    development data, never below a fraction of the physical scale."""
    if partition not in FIT_PARTITIONS:
        raise ValueError(f"normalisation may not be fitted on {partition!r} data")
    columns: dict[str, list[float]] = {}
    for vector in vectors:
        for name, value in vector.values.items():
            if vector.valid[name]:
                columns.setdefault(name, []).append(value)
    scales = {}
    for name, values in columns.items():
        if len(values) < 2:
            continue
        centre = statistics.median(values)
        mad = statistics.median(abs(v - centre) for v in values) * 1.4826
        scales[name] = max(mad, floor_fraction * physical_scale(name))
    return Normaliser(f"fitted/{partition}", scales,
                      f"fitted on {sum(1 for _ in columns)} features, {partition}")


def angular_distance(a_rad: float, b_rad: float, period: float = 2 * math.pi) -> float:
    """Smallest absolute difference between two angles with a period."""
    d = math.fmod(abs(a_rad - b_rad), period)
    return min(d, period - d)
