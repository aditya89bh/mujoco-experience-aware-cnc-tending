"""Analysis of memory experiments: retrieval behaviour and physical outcomes.

Retrieval metrics come from the decision traces and retrieval statistics
the memory policies record in each episode; physical outcomes from the
episode records, paired by condition (set, scenario, severity, part,
seed) across controllers. These are Phase 6 engineering measurements on
a small validation matrix, not the definitive comparison.

Relevance is defined by explicit criteria, not by scenario identity: a
retrieved experience is *relevant* if it passed the hard compatibility
filter (same stage, observed condition, part control, machine state and
part type, an action on offer, valid parameters) and its contextual
similarity is at least 0.5. Compatibility holds by construction for every
counted experience, so the incompatible-recommendation rate measures
whether anything slipped through.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from typing import Any

from cnc_tending.analysis.recovery_benchmark import mcnemar_exact, wilson

MEMORY = ("structured-memory", "hybrid-memory")


def _quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))] if ordered else 0.0


def condition(record: dict[str, Any]) -> str:
    s = record["spec"]
    return "|".join((record["set"], s["failure_id"], s["severity"], s["part"],
                     str(s["seed"])))


def executed(record: dict[str, Any]) -> list[str]:
    return [e["variant"] for e in record["recovery_events"] if e["result"]]


def retrieval_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in MEMORY:
        mine = [r for r in records if r["spec"]["controller"] == name]
        traces = [t for r in mine for t in r.get("traces", [])]
        stats = [s for r in mine for s in r.get("retrieval_stats", [])]
        decided = [t for t in traces if t["confidence"] != "none" or t["candidates"]]
        reordered = [t for t in traces if t["proposed"] != list(t["offered"])
                     and t["offered"]]
        recommended = [t for t in traces if t["confidence"] == "recommend"]
        top = [t["candidates"][0][1] for t in traces if t["candidates"]]
        out[name] = {
            "episodes": len(mine),
            "decisions": len(traces),
            "decisions_with_retrieval": len(stats),
            "confidence": dict(Counter(t["confidence"] for t in traces)),
            "abstention_rate": (sum(t["fallback"] != "" for t in traces) / len(traces)
                                if traces else None),
            "fallback_reasons": dict(Counter(t["fallback"].split(":")[0]
                                             for t in traces if t["fallback"])),
            "reordered_decisions": len(reordered),
            "recommendations": len(recommended),
            "recommended_and_executed_first": sum(
                1 for t in recommended if t["executed"] == t["proposed"][0]),
            "incompatible_recommendations": sum(
                1 for t in recommended if t["proposed"][0] not in t["offered"]),
            "demotions": sum(1 for t in traces if t["confidence"] == "discourage"),
            "escalated_first_by_memory": sum(
                1 for t in traces if t["proposed"] and t["offered"]
                and t["proposed"][0] == "escalate()"
                and t["offered"][0] != "escalate()"),
            "adaptations": sum(len(t["adaptations"]) for t in traces),
            "compatible_candidates_median": (statistics.median(
                s["compatible"] for s in stats) if stats else None),
            "admitted_candidates_median": (statistics.median(
                s["admitted"] for s in stats) if stats else None),
            "relevant_rate": (sum(s["admitted"] > 0 for s in stats) / len(stats)
                              if stats else None),
            "top_similarity": ({"median": statistics.median(top), "min": min(top),
                                "max": max(top)} if top else None),
            "latency_s": ({"median": statistics.median(s["latency_s"] for s in stats),
                           "p95": _quantile([s["latency_s"] for s in stats], 0.95),
                           "max": max(s["latency_s"] for s in stats)}
                          if stats else None),
            "store_size": sorted({s["store_size"] for s in stats}),
            "memory_notes": sorted({n for r in mine
                                    for n in r.get("memory_notes", [])}),
            "decided_with_evidence": len(decided),
        }
    return out


def outcome(record: dict[str, Any]) -> str:
    return str(record["terminal"]["category"])


def physical_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_set: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(list))
    for r in records:
        by_set[r["set"]][r["spec"]["controller"]].append(r)
    report: dict[str, Any] = {}
    for name, controllers in sorted(by_set.items()):
        section: dict[str, Any] = {"controllers": {}}
        for ctl, rs in sorted(controllers.items()):
            done = sum(outcome(r) == "completed" for r in rs)
            attempts = [len(executed(r)) for r in rs]
            section["controllers"][ctl] = {
                "episodes": len(rs),
                "completed": wilson(done, len(rs)),
                "safe_stop": sum(outcome(r) == "safe_stop" for r in rs),
                "unsafe_stop": sum(outcome(r) == "unsafe_stop" for r in rs),
                "recovered": sum(r["evaluation"]["verdict"] == "recovered" for r in rs),
                "recovery_actions": sum(attempts),
                "mean_recovery_actions": sum(attempts) / len(rs) if rs else 0.0,
                "mean_cycle_s_completed": (statistics.mean(
                    r["cycle_time_s"] for r in rs if outcome(r) == "completed")
                    if done else None),
                "fallback_decisions": sum(len(r.get("fallbacks", [])) for r in rs),
            }
        base = {condition(r): r for r in controllers.get("reactive", [])}
        for ctl in MEMORY:
            if ctl not in controllers or not base:
                continue
            pairs = [(base[condition(r)], r) for r in controllers[ctl]
                     if condition(r) in base]
            better = [condition(m) for b, m in pairs
                      if outcome(m) == "completed" != outcome(b)]
            worse = [condition(m) for b, m in pairs
                     if outcome(b) == "completed" != outcome(m)]
            different = [condition(m) for b, m in pairs if executed(b) != executed(m)]
            extra = [m["cycle_time_s"] - b["cycle_time_s"] for b, m in pairs
                     if outcome(b) == outcome(m) == "completed"]
            section[f"reactive_vs_{ctl}"] = {
                "pairs": len(pairs),
                "different_actions": len(different),
                "conditions_with_different_actions": sorted(different),
                "memory_completed_reactive_not": sorted(better),
                "reactive_completed_memory_not": sorted(worse),
                "mcnemar_exact_p": mcnemar_exact(len(worse), len(better)),
                "fewer_recovery_actions": sum(len(executed(m)) < len(executed(b))
                                              for b, m in pairs),
                "more_recovery_actions": sum(len(executed(m)) > len(executed(b))
                                             for b, m in pairs),
                "unsafe_reactive_vs_memory": (
                    sum(outcome(b) == "unsafe_stop" for b, _ in pairs),
                    sum(outcome(m) == "unsafe_stop" for _, m in pairs)),
                "cycle_s_difference_when_both_complete": (
                    {"mean": statistics.mean(extra), "n": len(extra)}
                    if extra else None),
            }
        report[name] = section
    return report
