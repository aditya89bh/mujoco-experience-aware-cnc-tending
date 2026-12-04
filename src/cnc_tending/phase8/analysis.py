"""Phase 8 analysis, shared by every experiment.

Comparisons reuse the committed Phase 7 statistics unchanged: the ordered
paired outcome (safety, then completion, then time beyond 2 s, then
recovery attempts) with the exact sign test, and the four key outcomes S1
completion (exact McNemar), S2 time per jointly completed cycle
(Wilcoxon), S3 recovery attempts and S4 unsafe episodes, Holm-adjusted
across the four. Pairs are formed within one condition: a configuration
id includes its conditions, so two controllers pair only when they ran
the same configuration under the same conditions.

Per controller, the descriptive measures are completion, failed first
grasps, failed first seating, recovery attempts, time per completed
cycle, unsafe episodes and, for memory controllers, the memory decisions:
changed (memory departed from its fallback), abstained (too little
evidence to compare), consulted and kept, and *incorrect*: a changed
decision whose governed step then failed at the first attempt.

Every interval is a bootstrap or exact interval as in Phase 7; no result
of a small sample is called equivalence.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from cnc_tending.evaluation import statistics
from cnc_tending.evaluation.paired import Pair, by_configuration
from cnc_tending.phase8.runner import unsafe

Record = Mapping[str, Any]
ABSTAIN = ("no memory", "no alternative with enough independent evidence")


def memory_decisions(r: Record) -> dict[str, int]:
    out = {"decisions": 0, "changed": 0, "abstained": 0, "kept": 0, "incorrect": 0}
    for e in r.get("memory", []):
        out["decisions"] += 1
        if e.get("changed"):
            out["changed"] += 1
            local = r.get("local", {}).get(e["choice"], {})
            out["incorrect"] += int(not local.get("success", True))
        elif e.get("reason") in ABSTAIN:
            out["abstained"] += 1
        else:
            out["kept"] += 1
    return out


def summary(records: Sequence[Record]) -> dict[str, Any]:
    n = len(records)
    done = [r for r in records if r.get("success") and not r.get("exception")]
    times = [float(r["cycle_time_s"]) for r in done]
    memory: dict[str, int] = defaultdict(int)
    for r in records:
        for k, v in memory_decisions(r).items():
            memory[k] += v
    return {
        "episodes": n, "completed": len(done),
        "completion": round(len(done) / n, 4) if n else None,
        "failed_first_grasp": sum(1 for r in records if not r.get("local", {})
                                  .get("grip", {}).get("success", True)),
        "failed_first_seating": sum(1 for r in records if not r.get("local", {})
                                    .get("insertion", {}).get("success", True)),
        "recovery_attempts": sum(int(r.get("recovery_attempts", 0)) for r in records),
        "mean_completed_cycle_s": round(sum(times) / len(times), 2) if times else None,
        "unsafe": sum(1 for r in records if unsafe(r)),
        "dropped": sum(1 for r in records if r.get("dropped")),
        "exceptions": sum(1 for r in records if r.get("exception")),
        "memory": dict(memory)}


def by(records: Sequence[Record], key: Callable[[Record], str]
       ) -> dict[str, list[Record]]:
    out: dict[str, list[Record]] = defaultdict(list)
    for r in records:
        out[key(r)].append(r)
    return dict(sorted(out.items()))


def pairs(records: Sequence[Record], a: str, b: str) -> list[Pair]:
    return [Pair(c, g[a], g[b]) for c, g in sorted(by_configuration(records).items())
            if a in g and b in g]


def compare(records: Sequence[Record], a: str, b: str) -> dict[str, Any]:
    found = pairs(records, a, b)
    if not found:
        return {"a": a, "b": b, "pairs": 0}
    return {"a": a, "b": b, "pairs": len(found),
            "primary_outcome": statistics.primary_outcome(found),
            "key_outcomes": statistics.key_outcomes(found)}


def brief(result: Mapping[str, Any]) -> dict[str, Any]:
    """The headline numbers of ``compare``."""
    if not result.get("pairs"):
        return {"pairs": 0}
    po, ko = result["primary_outcome"], result["key_outcomes"]
    s1, s3, s4 = ko["S1 completion"], ko["S3 recovery attempts"], ko["S4 unsafe"]
    s2 = ko["S2 time"]["completed_cycle_saving_s"]
    return {"pairs": result["pairs"], "better": po["better"], "same": po["same"],
            "worse": po["worse"], "p_value": round(po["p_value"], 4),
            "net": po["net"], "completed_a": s1["both"] + s1["only_a"],
            "completed_b": s1["both"] + s1["only_b"],
            "completion_difference": s1["difference"],
            "time_saving_s": {k: s2.get(k) for k in ("n", "mean", "low", "high")},
            "attempts_a": s3["a_total"], "attempts_b": s3["b_total"],
            "unsafe_a": s4["a"]["unsafe"]["k"], "unsafe_b": s4["b"]["unsafe"]["k"],
            "holm": {k: round(v["holm"], 4) for k, v in ko["p_values"].items()}}


def changed_against(records: Sequence[Record], memory: str, reference: str
                    ) -> dict[str, int]:
    """Memory decisions that departed from the fallback, by how the episode
    then compared with the reference (normally memory-disabled-v3, the
    fallback alone, on the same configuration and conditions)."""
    from cnc_tending.evaluation.paired import outcome

    out = {"configurations_with_change": 0, "better": 0, "same": 0, "worse": 0}
    for p in pairs(records, memory, reference):
        if any(e.get("changed") for e in p.a.get("memory", [])):
            out["configurations_with_change"] += 1
            out[outcome(p)] += 1
    return out


def chosen(r: Record) -> dict[str, str]:
    return {d["choice"]: d["chosen"]["name"] for d in r.get("decisions", [])}


def stability(records: Sequence[Record], field: str = "observation",
              reference: str = "accurate") -> dict[str, dict[str, Any]]:
    """Per controller and condition: the share of decisions that equal the
    controller's decision for the same unit under the reference condition."""
    base = {(r["unit"], r["controller"]): chosen(r) for r in records
            if r.get(field) == reference}
    out: dict[str, dict[str, Any]] = defaultdict(dict)
    for rows in by(records,
                   lambda r: f"{r['controller']}\t{r.get(field)}").values():
        name, condition = rows[0]["controller"], str(rows[0].get(field))
        same = total = 0
        for r in rows:
            ref = base.get((r["unit"], name))
            if ref is None:
                continue
            for choice, option in chosen(r).items():
                total += 1
                same += int(ref.get(choice) == option)
        out[name][condition] = {"decisions": total, "same_as_reference": same,
                                "share": round(same / total, 4) if total else None}
    return dict(out)


def degradation(records: Sequence[Record], controller: str, field: str,
                worse: str, reference: str) -> dict[str, Any]:
    """Paired by unit, within one controller: completion under ``worse``
    minus under ``reference`` (bootstrap interval) and the ordered outcome
    counts."""
    from cnc_tending.evaluation.paired import outcome

    rows = [r for r in records if r["controller"] == controller]
    ref = {r["unit"]: r for r in rows if r.get(field) == reference}
    found = [Pair(r["unit"], r, ref[r["unit"]]) for r in rows
             if r.get(field) == worse and r["unit"] in ref]
    diff = statistics.bootstrap_mean(
        [float(bool(p.a.get("success"))) - float(bool(p.b.get("success")))
         for p in found])
    counts: dict[str, int] = defaultdict(int)
    for p in found:
        counts[outcome(p)] += 1
    return {"controller": controller, "pairs": len(found),
            "completion_difference": diff, "better": counts["better"],
            "same": counts["same"], "worse": counts["worse"]}
