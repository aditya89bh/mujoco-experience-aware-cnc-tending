"""Item 61: run every committed analysis on the final records.

Nothing here adds a method: it calls the measures (items 26-35), the
paired and decision analyses (items 36-44) and the statistics (items
45-53) on the frozen records and gathers their output in one document.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from cnc_tending.evaluation import metrics, paired, statistics

MEASURES = {"completion": metrics.completion_metrics, "time": metrics.time_metrics,
            "recovery_time": metrics.recovery_time_metrics,
            "recovery_attempts": metrics.attempt_metrics,
            "gripping": metrics.grip_metrics, "transport": metrics.transport_metrics,
            "insertion": metrics.insertion_metrics, "safety": metrics.safety_metrics,
            "memory": metrics.memory_metrics, "overhead": metrics.overhead_metrics}
MEMORY = ("memory-hybrid-v3", "memory-structured-v3")
COMPARISONS = (statistics.PRIMARY, *statistics.SECONDARY)


def measures(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Every measure per controller, for each group and both together."""
    out: dict[str, Any] = {}
    for label, subset in (("all", records),
                          *((g, [r for r in records if r.get("group") == g])
                            for g in statistics.GROUPS)):
        out[label] = {name: metrics.summarise(subset, f)
                      for name, f in MEASURES.items()}
        out[label]["time_per_completed_part"] = metrics.time_per_completed_part(subset)
        out[label]["decision_overhead"] = metrics.decision_overhead(subset)
    out["store"] = metrics.store_footprint()
    return out


def decisions(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """What memory changed and whether the episode was better (items 37-44),
    for both memory controllers against tuned-v3 and memory-disabled-v3."""
    out: dict[str, Any] = {}
    for memory in MEMORY:
        changed = paired.changed_decisions(records, memory)
        out[memory] = {
            "changed_decisions": changed,
            "changes_vs_tuned": paired.summarise_changes(changed, "tuned-v3"),
            "changes_vs_disabled": paired.summarise_changes(changed,
                                                            "memory-disabled-v3"),
            "differing_from_tuned": paired.differing_decisions(records, memory,
                                                               "tuned-v3"),
            "grip": paired.grip_comparison(records, memory),
            "carry": paired.carry_comparison(records, memory),
            "insertion": paired.insertion_comparison(records, memory),
            "abstentions": paired.abstentions(records, memory),
            "unsuccessful_experience": paired.failure_evidence(records, memory),
            "attribution_vs_tuned": paired.attribution(records, memory),
            "attribution_vs_disabled": paired.attribution(records, memory,
                                                          "memory-disabled-v3")}
    return out


def full(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {"episodes": len(records),
            "statistics": statistics.analyse(records),
            "paired_outcomes": {f"{a} vs {b}": paired.compare(records, a, b)
                                for a, b in COMPARISONS},
            "measures": measures(records),
            "decisions": decisions(records)}
