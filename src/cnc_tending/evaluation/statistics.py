"""Phase 7 statistical analysis (items 45-53), as fixed in the protocol
(section 7). Unit: the configuration. Intervals are 95 %. Bootstraps use
10,000 resamples of configurations with seed 7.

The Wilson interval and the exact McNemar test are the ones used since
Phase 5 (``analysis.recovery_benchmark``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from cnc_tending.analysis.recovery_benchmark import mcnemar_exact, wilson
from cnc_tending.evaluation.metrics import completion_metrics
from cnc_tending.evaluation.paired import Pair, pairs

Record = Mapping[str, Any]
RESAMPLES = 10_000
SEED = 7
GROUPS = {"A": "normal variation", "B": "injected failures"}
# Practical thresholds (protocol section 2), fixed before any result.
THRESHOLDS = {"completion": 0.05, "time_s": 3.0, "time_per_part": 0.03,
              "retries": 0.25, "unsafe": 0.0}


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


# --- item 46: paired completion ---------------------------------------------------

def bootstrap_mean(values: Sequence[float], resamples: int = RESAMPLES,
                   seed: int = SEED) -> dict[str, float | None]:
    """Mean of paired differences with a percentile bootstrap 95 %
    interval (configurations resampled with replacement)."""
    if not values:
        return {"mean": None, "low": None, "high": None}
    data = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    means = data[rng.integers(0, len(data), (resamples, len(data)))].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return {"mean": float(data.mean()), "low": float(low), "high": float(high)}


def practical(estimate: float | None, low: float | None, high: float | None,
              threshold: float) -> str:
    """Protocol section 2, for a difference a - b (positive favours a when
    larger is better; callers orient the sign so that it does):

    - meaningful: the interval excludes zero and the estimate reaches the
      threshold;
    - detectable but small: the interval excludes zero, estimate below it;
    - practically equivalent: the whole interval lies within +-threshold;
    - inconclusive: otherwise."""
    if estimate is None or low is None or high is None:
        return "not estimable"
    excludes_zero = low > 0 or high < 0
    if excludes_zero and abs(estimate) >= threshold > 0:
        return "meaningful " + ("benefit" if estimate > 0 else "loss")
    if excludes_zero:
        return "detectable but small " + ("benefit" if estimate > 0 else "loss")
    if threshold > 0 and -threshold < low and high < threshold:
        return "practically equivalent"
    return "inconclusive"


def _completed(r: Record) -> int:
    return int(completion_metrics(r)["completed"])


def paired_completion(found: Sequence[Pair]) -> dict[str, Any]:
    """Exact McNemar on the discordant pairs; the paired difference in
    completion rate (a - b) with its bootstrap interval and practical
    classification against 5 percentage points."""
    only_a = sum(1 for p in found if _completed(p.a) and not _completed(p.b))
    only_b = sum(1 for p in found if _completed(p.b) and not _completed(p.a))
    diff = bootstrap_mean([_completed(p.a) - _completed(p.b) for p in found])
    return {"pairs": len(found), "both": sum(1 for p in found
                                             if _completed(p.a) and _completed(p.b)),
            "only_a": only_a, "only_b": only_b,
            "neither": len(found) - only_a - only_b - sum(
                1 for p in found if _completed(p.a) and _completed(p.b)),
            "difference": diff, "p_value": mcnemar_exact(only_a, only_b),
            "test": "exact McNemar",
            "practical": practical(diff["mean"], diff["low"], diff["high"],
                                   THRESHOLDS["completion"])}


def completion_comparison(records: Sequence[Record], a: str, b: str
                          ) -> dict[str, Any]:
    found, missing = pairs(records, a, b)
    return {"a": a, "b": b, "missing": len(missing), **paired_completion(found)}
