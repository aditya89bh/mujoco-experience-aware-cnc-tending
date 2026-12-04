"""Item 41: the declared analysis of each Phase 8 experiment.

Each function takes an experiment's records and returns the comparisons
its protocol (``docs/PHASE8_PROTOCOLS.md``) declared, computed with the
Phase 7 statistics (``phase8.analysis``), plus the declared descriptive
tables. Nothing here chooses a comparison after seeing results: the
pairs, families and Holm groups are written below exactly as declared.
Records that raised are kept and count as not completed.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from cnc_tending.analysis.recovery_benchmark import mcnemar_exact
from cnc_tending.evaluation import statistics
from cnc_tending.phase8 import analysis
from cnc_tending.phase8.runner import unsafe

Record = Mapping[str, Any]
HYBRID, TUNED = "memory-hybrid-v3", "tuned-v3"
DISABLED, STRUCTURED = "memory-disabled-v3", "memory-structured-v3"


def _family(records: Sequence[Record], comparisons: Mapping[str, tuple[str, str]]
            ) -> dict[str, Any]:
    """Each named comparison's headline numbers, with the primary-outcome
    p-values Holm-adjusted across the family."""
    out = {name: analysis.brief(analysis.compare(records, a, b))
           for name, (a, b) in comparisons.items()}
    raw = {k: v["p_value"] for k, v in out.items() if v.get("pairs")}
    for k, p in statistics.holm(raw).items():
        out[k]["p_holm_family"] = round(p, 4)
    return out


def _summaries(records: Sequence[Record], *fields: str) -> dict[str, Any]:
    def key(r: Record) -> str:
        return "|".join([str(r["controller"]), *(str(r.get(f)) for f in fields)])
    return {k: analysis.summary(v) for k, v in analysis.by(records, key).items()}


def _check(records: Sequence[Record]) -> dict[str, Any]:
    return {"episodes": len(records),
            "exceptions": sum(1 for r in records if r.get("exception")),
            "harness_errors": sum(1 for r in records if r.get("harness_error")),
            "unsafe": sum(1 for r in records if unsafe(r))}


# --- B. imperfect measurements ------------------------------------------------------

LEVELS = ("accurate", "mild", "large")


def observation(records: Sequence[Record]) -> dict[str, Any]:
    at = {lv: [r for r in records if r.get("observation") == lv] for lv in LEVELS}
    primary = {lv: analysis.brief(analysis.compare(at[lv], HYBRID, TUNED))
               for lv in LEVELS}
    raw = {lv: v["p_value"] for lv, v in primary.items() if v.get("pairs")}
    for lv, p in statistics.holm(raw).items():
        primary[lv]["p_holm_levels"] = round(p, 4)
    secondary = {lv: {f"{m} vs {ref}": analysis.brief(analysis.compare(at[lv], m, ref))
                      for m in (HYBRID, STRUCTURED) for ref in (TUNED, DISABLED)}
                 for lv in LEVELS}
    within = {c: {lv: analysis.degradation(records, c, "observation", lv, "accurate")
                  for lv in ("mild", "large")}
              for c in sorted({str(r["controller"]) for r in records})}
    changed = {lv: {m: analysis.changed_against(at[lv], m, DISABLED)
                    for m in (HYBRID, STRUCTURED)} for lv in LEVELS}
    return {"check": _check(records), "primary_hybrid_vs_tuned": primary,
            "secondary": secondary, "large_vs_accurate_within": within,
            "stability": analysis.stability(records),
            "changed_vs_disabled": changed,
            "summary": _summaries(records, "observation")}


# --- C. unfamiliar workpieces -------------------------------------------------------

def parts(records: Sequence[Record]) -> dict[str, Any]:
    structured_changed = sum(
        1 for r in records if r["controller"] == STRUCTURED
        for e in r.get("memory", []) if e.get("changed"))
    reasons: dict[str, int] = defaultdict(int)
    for r in records:
        if r["controller"] == HYBRID:
            for e in r.get("memory", []):
                reasons[str(e.get("reason", ""))[:40]] += 1
    stops: dict[str, int] = defaultdict(int)
    for r in records:
        if not r.get("success"):
            stops[f"{r['part']}|{r['controller']}|{r.get('failed_stage', '')}"] += 1
    return {"check": _check(records),
            "primary_hybrid_vs_tuned": analysis.brief(
                analysis.compare(records, HYBRID, TUNED)),
            "secondary": _family(records, {
                "hybrid vs disabled": (HYBRID, DISABLED),
                "structured vs disabled": (STRUCTURED, DISABLED)}),
            "structured_changed_decisions": structured_changed,
            "hybrid_reasons": dict(sorted(reasons.items())),
            "hybrid_changed_vs_disabled": analysis.changed_against(
                records, HYBRID, DISABLED),
            "stops": dict(sorted(stops.items())),
            "summary": _summaries(records, "part")}


# --- D. memory size and diversity ---------------------------------------------------

P8 = "memory-hybrid-p8-"
SIZES = ("x25a", "x25b", "x50a", "x100")


def memory(records: Sequence[Record]) -> dict[str, Any]:
    secondary = {"x100 vs tuned": (P8 + "x100", TUNED),
                 "div450 vs original": (P8 + "div450", HYBRID),
                 "nofail vs x100": (P8 + "nofail", P8 + "x100")}
    for c in ("grip", "carry", "insertion"):
        secondary[f"x100-{c} vs disabled"] = (f"{P8}x100-{c}", DISABLED)
    curve: dict[str, Any] = {}
    for name in (HYBRID, *(P8 + s for s in SIZES)):
        rows = [r for r in records if r["controller"] == name]
        curve[name] = {"completion": statistics.bootstrap_mean(
            [float(bool(r.get("success"))) for r in rows]), "episodes": len(rows)}
    timing: dict[str, Any] = {}
    for name, rows in analysis.by(records, lambda r: str(r["controller"])).items():
        calls = [float(t) for r in rows for t in r.get("selector_calls_s", [])]
        timing[name] = statistics.describe(calls) if calls else None
    return {"check": _check(records),
            "primary_x100_vs_original": analysis.brief(
                analysis.compare(records, P8 + "x100", HYBRID)),
            "secondary": _family(records, secondary),
            "size_curve": curve, "selector_time_s": timing,
            "changed_vs_disabled": {
                name: analysis.changed_against(records, name, DISABLED)
                for name in sorted({str(r["controller"]) for r in records})
                if name.startswith("memory-hybrid")},
            "summary": _summaries(records)}


# --- E. multiple failures -----------------------------------------------------------

def multiple(records: Sequence[Record]) -> dict[str, Any]:
    from cnc_tending.phase8.failures import safety_audit

    combined = [r for r in records if len(r.get("failures", [])) == 2]
    single = [r for r in records if len(r.get("failures", [])) == 1]
    order = {"unsafe": 0, "stopped": 1, "completed": 2}

    def level(r: Record) -> int:
        if unsafe(r):
            return order["unsafe"]
        return order["completed"] if r.get("success") else order["stopped"]

    alone: dict[tuple[str, str], list[Record]] = defaultdict(list)
    for r in single:
        alone[(r["unit"], r["controller"])].append(r)
    interaction: dict[str, dict[str, int]] = {}
    for r in combined:
        pair = alone.get((r["unit"], r["controller"]), [])
        if len(pair) != 2:
            continue
        worst = min(level(x) for x in pair)
        row = interaction.setdefault(str(r["controller"]),
                                     {"worse": 0, "same": 0, "better": 0})
        d = level(r) - worst
        row["worse" if d < 0 else "better" if d > 0 else "same"] += 1
    audits = {r["key"]: safety_audit(r) for r in records}
    fired: dict[str, int] = defaultdict(int)
    for r in combined:
        status = [a.get("status") for a in r.get("activations", [])]
        second = status[1] if len(status) > 1 else None
        fired[f"{r['failures'][1][2]}|second {second}"] += 1
    return {"check": _check(records),
            "primary_hybrid_vs_tuned_combined": analysis.brief(
                analysis.compare(combined, HYBRID, TUNED)),
            "secondary_hybrid_vs_disabled_combined": analysis.brief(
                analysis.compare(combined, HYBRID, DISABLED)),
            "interaction_vs_worse_single": interaction,
            "second_failure_fired": dict(sorted(fired.items())),
            "audit_findings": {k: v for k, v in audits.items() if v},
            "summary_combined": _summaries(combined, "part"),
            "summary_by_pair_and_timing": {
                k: analysis.summary(v) for k, v in analysis.by(
                    combined, lambda r: f"{r['controller']}|"
                    f"{'+'.join(f[0] for f in r['failures'])}|{r['failures'][1][2]}"
                ).items()},
            "summary_single": _summaries(single)}


# --- F. degradation (unit: the sequence) --------------------------------------------

LATE = range(4, 8)


def sequence_sign(records: Sequence[Record], a: str, b: str,
                  cycles: range | None = None) -> dict[str, Any]:
    done: dict[tuple[str, str], int] = defaultdict(int)
    seen: set[tuple[str, str]] = set()
    for r in records:
        if cycles is not None and int(r["cycle"]) not in cycles:
            continue
        key = (str(r["sequence"]), str(r["controller"]))
        seen.add(key)
        done[key] += int(bool(r.get("success")))
    sequences = sorted({s for s, c in seen if (s, a) in seen and (s, b) in seen})
    diffs = [done[(s, a)] - done[(s, b)] for s in sequences]
    better, worse = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
    return {"a": a, "b": b, "sequences": len(sequences), "better": better,
            "same": len(diffs) - better - worse, "worse": worse,
            "completed_a": sum(done[(s, a)] for s in sequences),
            "completed_b": sum(done[(s, b)] for s in sequences),
            "p_value": round(mcnemar_exact(better, worse), 4),
            "mean_difference": statistics.bootstrap_mean([float(d) for d in diffs])}


def degradation(records: Sequence[Record]) -> dict[str, Any]:
    online, updating = "conventional-online-p8", "memory-hybrid-updating-p8"
    secondary = {"updating vs frozen": sequence_sign(records, updating, HYBRID),
                 "online vs tuned": sequence_sign(records, online, TUNED),
                 "updating vs online": sequence_sign(records, updating, online)}
    for k, p in statistics.holm({k: v["p_value"] for k, v in secondary.items()}
                                ).items():
        secondary[k]["p_holm_family"] = round(p, 4)
    late = {name: sequence_sign(records, a, b, LATE) for name, (a, b) in {
        "hybrid vs tuned": (HYBRID, TUNED), "updating vs frozen": (updating, HYBRID),
        "online vs tuned": (online, TUNED)}.items()}
    by_cycle = {k: analysis.summary(v) for k, v in analysis.by(
        records, lambda r: f"{r['controller']}|{r['condition']}|c{int(r['cycle'])}"
    ).items()}
    carry: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in records:
        option = analysis.chosen(r).get("carry", "-")
        carry[f"{r['controller']}|c{int(r['cycle'])}"][option] += 1
    # updating memory: decisions differing from the frozen memory on the same cycle
    frozen = {(r["sequence"], r["cycle"]): r for r in records
              if r["controller"] == HYBRID}
    diverged = {"cycles": 0, "differing_decisions": 0, "better_local": 0,
                "worse_local": 0, "same_local": 0}
    for r in records:
        if r["controller"] != updating:
            continue
        f = frozen.get((r["sequence"], r["cycle"]))
        if f is None:
            continue
        diverged["cycles"] += 1
        mine, theirs = analysis.chosen(r), analysis.chosen(f)
        for choice, option in mine.items():
            if theirs.get(choice) not in (None, option):
                diverged["differing_decisions"] += 1
                a = r.get("local", {}).get(choice, {}).get("success")
                b = f.get("local", {}).get(choice, {}).get("success")
                key = "same_local" if a == b else (
                    "better_local" if a else "worse_local")
                diverged[key] += 1
    return {"check": _check(records),
            "primary_hybrid_vs_tuned": sequence_sign(records, HYBRID, TUNED),
            "secondary": secondary, "late_cycles_4_7": late,
            "by_cycle": by_cycle,
            "carry_by_cycle": {k: dict(v) for k, v in sorted(carry.items())},
            "updating_vs_frozen_decisions": diverged,
            "summary": _summaries(records, "condition")}


# --- G. experience transfer ---------------------------------------------------------

def transfer(records: Sequence[Record]) -> dict[str, Any]:
    target = "memory-hybrid-p8-target"
    return {"check": _check(records),
            "primary_source_vs_none": analysis.brief(
                analysis.compare(records, HYBRID, DISABLED)),
            "secondary": _family(records, {
                "target vs none": (target, DISABLED),
                "target vs source": (target, HYBRID),
                "source vs tuned": (HYBRID, TUNED)}),
            "changed_vs_disabled": {m: analysis.changed_against(records, m, DISABLED)
                                    for m in (HYBRID, target)},
            "summary": _summaries(records, "part")}


EXPERIMENTS = {"observation": observation, "parts": parts, "memory": memory,
               "multiple": multiple, "degradation": degradation,
               "transfer": transfer}
