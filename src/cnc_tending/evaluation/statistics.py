"""Phase 7 statistical analysis (items 45-53), as fixed in the protocol
(section 7). Unit: the configuration. Intervals are 95 %. Bootstraps use
10,000 resamples of configurations with seed 7.

The Wilson interval and the exact McNemar test are the ones used since
Phase 5 (``analysis.recovery_benchmark``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from cnc_tending.analysis.recovery_benchmark import wilson
from cnc_tending.evaluation.metrics import completion_metrics

Record = Mapping[str, Any]
RESAMPLES = 10_000
SEED = 7
GROUPS = {"A": "normal variation", "B": "injected failures"}


# --- item 45: completion rates ----------------------------------------------------

def completion_rates(records: Sequence[Record]) -> dict[str, dict[str, Any]]:
    """Per controller, the completion rate with its Wilson 95 % interval,
    for each group separately and for both together."""
    out: dict[str, dict[str, Any]] = {}
    for name in sorted({str(r["controller"]) for r in records}):
        mine = [r for r in records if r["controller"] == name]
        row: dict[str, Any] = {}
        for label, subset in (("all", mine),
                              *((g, [r for r in mine if r.get("group") == g])
                                for g in GROUPS)):
            if subset:
                done = sum(completion_metrics(r)["completed"] for r in subset)
                row[label] = wilson(done, len(subset))
        out[name] = row
    return out
