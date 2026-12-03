"""Where could memory change a recovery decision at all?

For every decision the policies faced (from decision traces: the offered
proposals in the reactive policy's order, the supervisor's refusals) the
decision is classed as:

- ``mandatory_stop``: only stopping or escalation was on offer;
- ``single_option``: one non-terminal action on offer (memory can only
  decide whether to try it or to stop);
- ``genuine_choice``: two or more non-terminal actions on offer.

An option the supervisor refused in every observed instance is not
feasible. Memory can plausibly improve a decision only if the corpus
holds evidence that distinguishes the options: for a genuine choice,
evidence about an alternative to the reactive default, or failures of the
default; for a single option, repeated independent failures (stopping
earlier would save time) or a success record (keep trying).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

TERMINAL = ("escalate()", "safe_stop()")


def decisions(records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    found = []
    for record in records:
        shape = record["spec"]["part"]
        for index, trace in enumerate(record.get("traces", [])):
            if not trace.get("offered"):
                continue
            condition = trace["condition"] or "unknown"
            found.append({"situation": f"{trace['stage']}|{condition}|{shape}",
                          "decision": index, "offered": list(trace["offered"]),
                          "refused": [v for v, _ in trace.get("refused", [])],
                          "episode": record["key"]})
    return found


def classify(offered: list[str], always_refused: set[str]) -> str:
    feasible = [v for v in offered if v not in TERMINAL and v not in always_refused]
    if not feasible:
        return "mandatory_stop"
    return "single_option" if len(feasible) == 1 else "genuine_choice"


def opportunities(records: Iterable[Mapping[str, Any]],
                  coverage: Mapping[str, Any]) -> dict[str, Any]:
    rows = decisions(records)
    groups: dict[tuple[str, tuple[str, ...]], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[(row["situation"], tuple(row["offered"]))].append(row)
    report: dict[str, Any] = {"decisions": len(rows), "kinds": {}, "situations": []}
    for (name, offered), items in sorted(groups.items()):
        seen = len(items)
        refused_counts: dict[str, int] = defaultdict(int)
        for item in items:
            for variant in set(item["refused"]):
                refused_counts[variant] += 1
        always = {v for v, n in refused_counts.items() if n == seen}
        kind = classify(list(offered), always)
        evidence = coverage.get("per_situation", {}).get(name, {}).get("variants", {})
        default = next((v for v in offered if v not in TERMINAL), None)
        alternatives = [v for v in offered if v not in TERMINAL and v != default
                        and v not in always]
        default_ev = evidence.get(default, {}) if default else {}
        if kind == "genuine_choice":
            plausible = bool(default_ev.get("failure_configurations")) or any(
                evidence.get(v, {}).get("configurations") for v in alternatives)
        elif kind == "single_option":
            plausible = (default_ev.get("failure_configurations", 0) >= 2
                         and not default_ev.get("success_configurations"))
        else:
            plausible = False
        report["situations"].append({
            "situation": name, "offered": list(offered), "kind": kind,
            "decisions": seen, "reactive_default": default,
            "always_refused": sorted(always),
            "evidence": {v: evidence[v] for v in offered if v in evidence},
            "memory_could_plausibly_help": plausible})
        report["kinds"][kind] = report["kinds"].get(kind, 0) + seen
    report["plausible_decisions"] = sum(s["decisions"] for s in report["situations"]
                                        if s["memory_could_plausibly_help"])
    return report
