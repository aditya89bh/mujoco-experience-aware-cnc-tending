"""Parameter recommendations (parameters/2, Phase 6B item 22).

Memory recommends a parameter value (today the re-entry and exit height
``raise_m``) only by ranking the action variants the v2 reactive policy
itself offers: the same grid (``recovery.v2.parameters.RAISE_M_V2``) and
the same validated range for every v2 controller. Memory never invents a
value, interpolates between values, or proposes one outside the range.

``profile`` summarises, per offered value, the aggregated evidence
(independent units, conservative success bounds), for traces and reports.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from cnc_tending.memory.v2.aggregation import ActionStats
from cnc_tending.memory.v2.evidence import Verdict, rank, wilson
from cnc_tending.recovery.v2.parameters import PARAMETER_BOUNDS_V2


def parameter_of(variant: str, name: str = "raise_m") -> float | None:
    inside = variant[variant.find("(") + 1:variant.rfind(")")]
    for item in inside.split(","):
        key, _, value = item.partition("=")
        if key == name:
            return float(value)
    return None


def in_range(variant: str) -> bool:
    for name, (low, high) in PARAMETER_BOUNDS_V2.items():
        value = parameter_of(variant, name)
        if value is not None and not low - 1e-9 <= value <= high + 1e-9:
            return False
    return True


def profile(stats: Mapping[str, ActionStats], offered: Sequence[str],
            name: str = "raise_m") -> list[dict[str, Any]]:
    rows = []
    for variant in offered:
        value = parameter_of(variant, name)
        if value is None:
            continue
        s = stats.get(variant)
        low, high = wilson(s.successes, s.weight) if s else (0.0, 1.0)
        rows.append({"variant": variant, name: value, "units": s.units if s else 0,
                     "lower": round(low, 3), "upper": round(high, 3)})
    return rows


def recommend(stats: Mapping[str, ActionStats], offered: Sequence[str],
              default: str, min_support: int = 2, margin: float = 0.1) -> Verdict:
    """The evidence-aware verdict over the offered, in-range variants only."""
    allowed = [v for v in offered if in_range(v)]
    return rank({v: s for v, s in stats.items() if v in allowed}, allowed,
                default if default in allowed else (allowed[0] if allowed else ""),
                min_support, margin)
