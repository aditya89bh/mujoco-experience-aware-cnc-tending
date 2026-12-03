"""Coverage of a strategy experience store (item 33).

The memory selectors can act only where an option has evidence from at
least ``MIN_CONFIGURATIONS`` independent configurations
(``memory.v3.selector``). This module counts, for each choice point, part
shape and option (by exact parameters, named by the option it was
recorded under), the independent configurations, episodes, local
successes and completions. It also reports the range of each similarity
feature seen per shape, and checks the cells a collection plan said it
would fill.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Any

from cnc_tending.memory.v3.experience import StrategyExperience
from cnc_tending.memory.v3.retrieval import scales
from cnc_tending.memory.v3.selector import MIN_CONFIGURATIONS


def cells(experiences: Iterable[StrategyExperience]) -> dict[str, dict[str, Any]]:
    """``"choice|shape|option"`` -> counts."""
    groups: dict[str, list[StrategyExperience]] = defaultdict(list)
    for e in experiences:
        groups[f"{e.choice}|{e.context.get('shape')}|{e.option.name}"].append(e)
    out = {}
    for key, group in sorted(groups.items()):
        out[key] = {
            "episodes": len(group),
            "configurations": len({e.configuration for e in group}),
            "local_success": sum(e.local_success for e in group),
            "completed": sum(e.episode_success for e in group),
            "unsafe": sum(e.dropped or e.episode_category == "unsafe_stop"
                          for e in group),
            "partitions": sorted({e.partition for e in group})}
    return out


def feature_ranges(experiences: Iterable[StrategyExperience]
                   ) -> dict[str, dict[str, tuple[float, float]]]:
    """Per ``choice|shape``, the min and max of every similarity feature."""
    seen: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for e in experiences:
        key = f"{e.choice}|{e.context.get('shape')}"
        for name in scales(e.choice):
            value = e.context.get(name)
            if value is not None and math.isfinite(float(value)):
                seen[key][name].append(float(value))
    return {k: {n: (round(min(v), 6), round(max(v), 6)) for n, v in features.items()}
            for k, features in sorted(seen.items())}


def check(experiences: Sequence[StrategyExperience],
          planned: Iterable[str]) -> dict[str, Any]:
    """Which planned ``choice|shape|option`` cells reach the evidence the
    selectors need."""
    found = cells(experiences)
    rows = {}
    for key in planned:
        n = found.get(key, {}).get("configurations", 0)
        rows[key] = {"configurations": n, "sufficient": n >= MIN_CONFIGURATIONS}
    return {"min_configurations": MIN_CONFIGURATIONS, "planned": rows,
            "sufficient": sum(r["sufficient"] for r in rows.values()),
            "insufficient": sorted(k for k, r in rows.items() if not r["sufficient"])}
