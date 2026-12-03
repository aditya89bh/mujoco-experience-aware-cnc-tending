"""Item 58: completeness and equivalent conditions of the final records.

Checks what the comparison rests on (protocol rule 2): every configuration
was run by every controller exactly once, every controller of a
configuration started from the same state with the same planned failure,
and where the failure's exposure differed between the two controllers of
a comparison, that difference is counted, not hidden.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from cnc_tending.evaluation import exposure, statistics

Record = Mapping[str, Any]


def conditions(records: Sequence[Record], controllers: Sequence[str]) -> dict[str, Any]:
    by: dict[str, dict[str, Record]] = defaultdict(dict)
    repeats = []
    for r in records:
        if r["controller"] in by[r["configuration"]]:
            repeats.append(r["key"])
        by[r["configuration"]][r["controller"]] = r
    incomplete = sorted(c for c, g in by.items() if set(g) != set(controllers))
    start_differs = sorted(
        c for c, g in by.items()
        if len({repr(r.get("initial_state")) for r in g.values()}) > 1)
    consistency = exposure.consistency(records)
    pairs: dict[str, Any] = {}
    for a, b in (statistics.PRIMARY, *statistics.SECONDARY):
        counts: Counter[str] = Counter()
        for group in by.values():
            if a in group and b in group and group[a].get("failure_id"):
                counts[exposure.pair_exposure(group[a], group[b])] += 1
        pairs[f"{a} vs {b}"] = dict(sorted(counts.items()))
    return {"configurations": len(by),
            "episodes": len(records),
            "per_controller": dict(sorted(Counter(r["controller"]
                                                  for r in records).items())),
            "per_group": dict(sorted(Counter(str(r.get("group"))
                                             for r in records).items())),
            "repeated": repeats,
            "incomplete_configurations": incomplete,
            "initial_state_differs": start_differs,
            "failure_configurations": consistency["configurations"],
            "failure_plan_differs": consistency["plans_differ"],
            "failure_activation_differs": consistency["activation_differs"],
            "pair_exposure": pairs}
