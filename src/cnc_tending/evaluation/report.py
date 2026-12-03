"""Items 62-65: result tables, generated from the frozen records and the
analysis, never typed by hand.

``tables`` returns Markdown for the required final results (specification
section 10): the controller comparison per group, memory against tuned
control, the memory decision breakdown, workpieces, failures and cost.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from cnc_tending.analysis.recovery_benchmark import wilson
from cnc_tending.evaluation import metrics
from cnc_tending.evaluation.controllers import CONTROLLERS

Record = Mapping[str, Any]
ORDER = ("fixed", "tuned-v3", "memory-disabled-v3", "memory-structured-v3",
         "memory-hybrid-v3")


def _f(value: Any, digits: int = 1, scale: float = 1.0) -> str:
    if value is None:
        return "-"
    return f"{float(value) * scale:.{digits}f}"


def _ci(row: Mapping[str, Any], digits: int = 1, scale: float = 1.0) -> str:
    if row.get("mean") is None:
        return "-"
    return (f"{_f(row['mean'], digits, scale)} "
            f"[{_f(row['low'], digits, scale)}, {_f(row['high'], digits, scale)}]")


def _table(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def controller_table(records: Sequence[Record]) -> str:
    """Episodes, completed (Wilson interval), unsafe, recovery attempts,
    mean completed cycle time, time per completed part, decision time."""
    rows = []
    for name in ORDER:
        mine = [r for r in records if r["controller"] == name]
        if not mine:
            continue
        done = sum(metrics.completion_metrics(r)["completed"] for r in mine)
        rate = wilson(done, len(mine))
        cycles = [float(r["cycle_time_s"]) for r in mine
                  if metrics.completion_metrics(r)["completed"]]
        per_part = metrics.time_per_completed_part(mine)[name]
        overhead = metrics.decision_overhead(mine)[name]
        rows.append([
            f"`{name}`", len(mine),
            f"{done} ({100 * rate['rate']:.1f} % [{100 * rate['low']:.1f}, "
            f"{100 * rate['high']:.1f}])",
            sum(metrics.unsafe(r) for r in mine),
            sum(int(r.get("recovery_attempts", 0)) for r in mine),
            _f(sum(cycles) / len(cycles) if cycles else None),
            _f(per_part["time_per_completed_part_s"]),
            _f(overhead["mean_decision_ms"], 2)])
    return _table(["Controller", "Episodes", "Completed (95 % CI)", "Unsafe",
                   "Recovery attempts", "Mean completed cycle (s)",
                   "Time per completed part (s)", "Decision time (ms)"], rows)


def versus_table(result: Mapping[str, Any]) -> str:
    """One comparison: primary outcome and S1-S4 with intervals, Holm
    p-values and practical classes."""
    p = result["primary_outcome"]
    k = result["key_outcomes"]
    pv = k["p_values"]
    s1, s2, s3, s4 = (k["S1 completion"], k["S2 time"], k["S3 recovery attempts"],
                      k["S4 unsafe"])
    rows = [
        ["Primary: paired outcome (better / same / worse)",
         f"{p['better']} / {p['same']} / {p['worse']}",
         f"net {_ci(p['net'], 3)}", f"{p['p_value']:.3g} (sign test)", "-"],
        ["S1 completion (both / only a / only b / neither)",
         f"{s1['both']} / {s1['only_a']} / {s1['only_b']} / {s1['neither']}",
         f"{_ci(s1['difference'], 1, 100)} pp",
         f"{pv['S1 completion']['raw']:.3g} / {pv['S1 completion']['holm']:.3g}",
         s1["practical"]],
        ["S2 time saved per cycle, both completed (s)",
         f"n {s2['completed_cycle_saving_s'].get('n', 0)}, median "
         f"{_f(s2['completed_cycle_saving_s'].get('median'))}",
         _ci(s2["completed_cycle_saving_s"]),
         f"{pv['S2 time']['raw']:.3g} / {pv['S2 time']['holm']:.3g}",
         s2["completed_cycle_practical"]],
        ["Time per completed part saved (%)",
         f"{_f(s2['time_per_completed_part'].get('a_s'))} s vs "
         f"{_f(s2['time_per_completed_part'].get('b_s'))} s",
         (f"{_f(s2['time_per_completed_part'].get('relative_saving'), 1, 100)} "
          f"[{_f(s2['time_per_completed_part'].get('low'), 1, 100)}, "
          f"{_f(s2['time_per_completed_part'].get('high'), 1, 100)}]"),
         "-", s2["time_per_completed_part"].get("practical", "-")],
        ["S3 recovery attempts saved per episode",
         f"{s3['a_total']} vs {s3['b_total']} (fewer {s3['fewer']}, more "
         f"{s3['more']})", _ci(s3["attempts_saved"], 2),
         f"{pv['S3 recovery attempts']['raw']:.3g} / "
         f"{pv['S3 recovery attempts']['holm']:.3g}", s3["practical"]],
        ["S4 unsafe episodes", f"{s4['a']['unsafe']['k']} vs {s4['b']['unsafe']['k']}",
         f"only a {s4['only_a_unsafe']}, only b {s4['only_b_unsafe']}",
         f"{pv['S4 unsafe']['raw']:.3g} / {pv['S4 unsafe']['holm']:.3g}",
         "safety increase" if s4["safety_increase"] else "no increase"]]
    return _table(["Outcome", "Counts", "Estimate [95 % CI]", "p (raw / Holm)",
                   "Practical class"], rows)


def decision_table(records: Sequence[Record], memory: str) -> str:
    rows = [metrics.memory_metrics(r) for r in records if r["controller"] == memory]
    keys = ("memory_decisions", "changed_decisions", "changed_reliable",
            "changed_faster", "abstentions", "kept_fallback", "no_memory",
            "options_rejected_by_validation")
    episodes = sum(1 for r in rows if r["changed_decisions"])
    body = [[k.replace("_", " "), sum(int(r[k]) for r in rows)] for k in keys]
    body.append(["episodes with at least one change", episodes])
    return _table(["Memory decisions", "Count"], body)


def failure_table(records: Sequence[Record], controller: str) -> str:
    """For one controller, F01-F16: configurations, activated, completed,
    recovered (failure verdict), safe escalations, unsafe."""
    rows = []
    injected = [r for r in records if r.get("failure_id") and
                r["controller"] == controller]
    for failure in sorted({str(r["failure_id"]) for r in injected}):
        mine = [r for r in injected if r["failure_id"] == failure]
        rows.append([failure, len(mine),
                     sum(bool((r.get("activation") or {}).get("activated"))
                         for r in mine),
                     sum(metrics.completion_metrics(r)["completed"] for r in mine),
                     sum((r.get("failure") or {}).get("verdict") == "recovered"
                         for r in mine),
                     sum(metrics.safety_metrics(r)["safe_escalation"] for r in mine),
                     sum(metrics.unsafe(r) for r in mine)])
    return _table(["Failure", "Configurations", "Activated", "Completed",
                   "Recovered", "Safe escalations", "Unsafe"], rows)


def subgroup_table(groups: Mapping[str, Any]) -> str:
    """Exploratory subgroups of the primary comparison (unadjusted)."""
    rows = []
    for name, g in groups.items():
        if name == "status" or not isinstance(g, Mapping):
            continue
        exposed = g.get("exposure")
        rows.append([name, g["pairs"], f"{g['better']} / {g['same']} / {g['worse']}",
                     f"{g['a_completed']} vs {g['b_completed']}", g["both_completed"],
                     _f(g["mean_cycle_saving_s"], 2), _f(g["mean_attempts_saved"], 2),
                     f"{g['a_unsafe']} vs {g['b_unsafe']}",
                     "-" if exposed is None else exposed["both"]])
    return _table(["Subgroup", "Pairs", "Better / same / worse", "Completed (a vs b)",
                   "Both completed", "Cycle saved (s)", "Attempts saved",
                   "Unsafe (a vs b)", "Failure activated for both"], rows)


def cost_table(analysis: Mapping[str, Any]) -> str:
    """Decision time per controller and the store each memory controller reads."""
    overhead = analysis["measures"]["all"]["decision_overhead"]
    store = analysis["measures"]["store"]
    rows = []
    for name in ORDER:
        o = overhead.get(name)
        if o is None:
            continue
        reads = name in ("memory-hybrid-v3", "memory-structured-v3")
        rows.append([f"`{name}`", o["decisions"], _f(o["mean_decision_ms"], 2),
                     _f(o["max_decision_ms"], 2), _f(o["extra_over_baseline_ms"], 2),
                     f"{store['entries']} entries, {store['bytes'] / 1e6:.1f} MB"
                     if reads else "-"])
    return _table(["Controller", "Decisions", "Mean decision (ms)",
                   "Max decision (ms)", "Extra over tuned-v3 (ms)", "Store read"], rows)


def tables(records: Sequence[Record], analysis: Mapping[str, Any]) -> str:
    groups = (("Normal variation (Group A)", "A"), ("Injected failures (Group B)", "B"),
              ("Combined", None))
    out = ["<!-- generated by evaluation.report from the frozen records -->"]
    for title, group in groups:
        subset = [r for r in records if group is None or r.get("group") == group]
        out += [f"### {title}", "", controller_table(subset), ""]
    primary = analysis["statistics"]["primary"]
    out += ["### memory-hybrid-v3 vs tuned-v3 (primary)", "",
            versus_table(primary), ""]
    for group, result in primary["by_group"].items():
        out += [f"#### Group {group} only", "", versus_table(result), ""]
    for result in analysis["statistics"]["secondary"]:
        out += [f"### {result['a']} vs {result['b']} (secondary)", "",
                versus_table(result), ""]
    for memory in ("memory-hybrid-v3", "memory-structured-v3"):
        out += [f"### Decisions of {memory}", "", decision_table(records, memory), ""]
    explore = analysis["statistics"]["exploratory"]
    note = ("Exploratory subgroups of the primary comparison (a = memory-hybrid-v3, "
            "b = tuned-v3): unadjusted, not confirmatory findings.")
    for label, groups in (("all configurations", explore["workpiece"]["all"]),
                          ("Group A", explore["workpiece"]["A"]),
                          ("Group B", explore["workpiece"]["B"])):
        out += [f"### Workpieces, {label} (exploratory)", "", note, "",
                subgroup_table(groups), ""]
    out += ["### Failure severity (exploratory)", "", note, "",
            subgroup_table(explore["severity"]["severity"]), "",
            "### Failure scenarios (exploratory)", "", note, "",
            subgroup_table(explore["scenario"]), "",
            "### Computational cost", "", cost_table(analysis), ""]
    for name in ORDER:
        if name in CONTROLLERS:
            out += [f"### Failures, {name}", "", failure_table(records, name), ""]
    return "\n".join(out) + "\n"
