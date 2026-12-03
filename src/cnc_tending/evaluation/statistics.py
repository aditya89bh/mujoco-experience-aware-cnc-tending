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


# --- item 47: manufacturing time --------------------------------------------------

def wilcoxon(differences: Sequence[float]) -> dict[str, Any]:
    """Two-sided Wilcoxon signed-rank test. Zero differences are dropped
    (Wilcoxon's method); tied absolute values get average ranks; the
    normal approximation uses the tie-corrected variance and a continuity
    correction."""
    import math

    found = [float(d) for d in differences if d != 0]
    n = len(found)
    if n == 0:
        return {"n": 0, "w_plus": 0.0, "p_value": 1.0}
    order = sorted(range(n), key=lambda i: abs(found[i]))
    ranks = [0.0] * n
    ties = 0.0
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(found[order[j + 1]]) == abs(found[order[i]]):
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        t = j - i + 1
        ties += t ** 3 - t
        i = j + 1
    w_plus = sum(r for r, d in zip(ranks, found, strict=True) if d > 0)
    mean = n * (n + 1) / 4
    var = n * (n + 1) * (2 * n + 1) / 24 - ties / 48
    if var <= 0:
        return {"n": n, "w_plus": w_plus, "p_value": 1.0}
    z = (abs(w_plus - mean) - 0.5) / math.sqrt(var)
    return {"n": n, "w_plus": w_plus,
            "p_value": min(1.0, math.erfc(max(z, 0.0) / math.sqrt(2)))}


def describe(values: Sequence[float]) -> dict[str, Any]:
    """Mean (bootstrap interval), median, standard deviation, range and the
    Wilcoxon test of paired differences."""
    data = np.asarray(values, dtype=float)
    if not len(data):
        return {"n": 0}
    return {"n": len(data), **bootstrap_mean(list(data)),
            "median": float(np.median(data)),
            "sd": float(data.std(ddof=1)) if len(data) > 1 else 0.0,
            "min": float(data.min()), "max": float(data.max()),
            "wilcoxon": wilcoxon(list(data))}


def _time(r: Record) -> float | None:
    t = r.get("cycle_time_s")
    return None if t is None else float(t)


def time_comparison(found: Sequence[Pair]) -> dict[str, Any]:
    """Time saved by a (b - a, positive when a is faster):

    - per completed cycle, only on configurations both completed (the
      protocol's S2), classified against 3 s;
    - all simulated time per configuration, completed or not;
    - time per completed part (all time / completions), as the relative
      saving of a with a bootstrap over configurations, against 3 %.
    Successful-cycle means of each controller alone are not compared,
    because the controllers complete different configurations."""
    both = [p for p in found if _completed(p.a) and _completed(p.b)]
    saved = [float(p.b["cycle_time_s"]) - float(p.a["cycle_time_s"]) for p in both]
    cycle = describe(saved)
    timed = [p for p in found if _time(p.a) is not None and _time(p.b) is not None]
    total = describe([float(_time(p.b) or 0.0) - float(_time(p.a) or 0.0)
                      for p in timed])
    return {"completed_cycle_saving_s": cycle,
            "completed_cycle_practical": practical(
                cycle.get("mean"), cycle.get("low"), cycle.get("high"),
                THRESHOLDS["time_s"]),
            "all_time_saving_s": total,
            "time_per_completed_part": per_part(timed)}


def per_part(found: Sequence[Pair], resamples: int = RESAMPLES,
             seed: int = SEED) -> dict[str, Any]:
    ta = np.asarray([_time(p.a) or 0.0 for p in found], dtype=float)
    tb = np.asarray([_time(p.b) or 0.0 for p in found], dtype=float)
    ca = np.asarray([_completed(p.a) for p in found], dtype=float)
    cb = np.asarray([_completed(p.b) for p in found], dtype=float)
    if not len(found) or not ca.sum() or not cb.sum():
        return {"a_s": None, "b_s": None, "relative_saving": None}

    def saving(index: np.ndarray) -> np.ndarray:
        a = ta[index].sum(axis=-1) / np.maximum(ca[index].sum(axis=-1), 1e-12)
        b = tb[index].sum(axis=-1) / np.maximum(cb[index].sum(axis=-1), 1e-12)
        return np.asarray((b - a) / b)
    rng = np.random.default_rng(seed)
    draws = saving(rng.integers(0, len(found), (resamples, len(found))))
    estimate = float(saving(np.arange(len(found))))
    low, high = (float(x) for x in np.percentile(draws, [2.5, 97.5]))
    return {"a_s": float(ta.sum()) / float(ca.sum()),
            "b_s": float(tb.sum()) / float(cb.sum()),
            "relative_saving": estimate, "low": low, "high": high,
            "practical": practical(estimate, low, high, THRESHOLDS["time_per_part"])}


# --- item 48: recovery attempts ---------------------------------------------------

def retry_comparison(found: Sequence[Pair]) -> dict[str, Any]:
    """Recovery attempts saved by a (b - a) over every pair (protocol S3),
    classified against 0.25 attempts per episode."""
    saved = describe([float(p.b.get("recovery_attempts", 0))
                      - float(p.a.get("recovery_attempts", 0)) for p in found])
    return {"attempts_saved": saved,
            "a_total": sum(int(p.a.get("recovery_attempts", 0)) for p in found),
            "b_total": sum(int(p.b.get("recovery_attempts", 0)) for p in found),
            "fewer": sum(1 for p in found if int(p.a.get("recovery_attempts", 0))
                         < int(p.b.get("recovery_attempts", 0))),
            "more": sum(1 for p in found if int(p.a.get("recovery_attempts", 0))
                        > int(p.b.get("recovery_attempts", 0))),
            "practical": practical(saved.get("mean"), saved.get("low"),
                                   saved.get("high"), THRESHOLDS["retries"])}


# --- item 49: safety --------------------------------------------------------------

def upper_bound_zero(n: int) -> float | None:
    """With no event in n episodes, the one-sided 95 % upper bound on the
    rate (exact: 1 - 0.05^(1/n); about 3/n). Zero observed unsafe episodes
    bound the rate; they do not show it is zero."""
    return None if n == 0 else 1 - 0.05 ** (1 / n)


def safety_comparison(found: Sequence[Pair]) -> dict[str, Any]:
    """Unsafe episodes (protocol S4) with exact McNemar on the discordant
    pairs, Wilson intervals and, where none occurred, the upper bound;
    drops, collisions and interlock rejections side by side. Any
    additional unsafe episode for a is a safety increase (protocol
    section 2: no increase is acceptable)."""
    from cnc_tending.evaluation.metrics import safety_metrics

    sa = [safety_metrics(p.a) for p in found]
    sb = [safety_metrics(p.b) for p in found]
    both = list(zip(sa, sb, strict=True))
    only_a = sum(1 for x, y in both if x["unsafe"] and not y["unsafe"])
    only_b = sum(1 for x, y in both if y["unsafe"] and not x["unsafe"])
    n = len(found)

    def side(rows: list[dict[str, Any]]) -> dict[str, Any]:
        k = sum(r["unsafe"] for r in rows)
        return {"unsafe": wilson(k, n),
                "upper_bound_if_zero": upper_bound_zero(n) if k == 0 else None,
                "dropped": sum(r["dropped"] for r in rows),
                "collision_episodes": sum(r["collision_episode"] for r in rows),
                "interlock_rejections": sum(r["interlock_rejections"] for r in rows),
                "unsafe_end_state": sum(r["unsafe_end_state"] for r in rows),
                "safe_escalations": sum(r["safe_escalation"] for r in rows)}
    a, b = side(sa), side(sb)
    return {"pairs": n, "a": a, "b": b, "only_a_unsafe": only_a,
            "only_b_unsafe": only_b, "p_value": mcnemar_exact(only_a, only_b),
            "test": "exact McNemar",
            "safety_increase": a["unsafe"]["k"] > b["unsafe"]["k"]
            or a["dropped"] > b["dropped"]
            or a["collision_episodes"] > b["collision_episodes"]
            or a["unsafe_end_state"] > b["unsafe_end_state"]}


# --- items 50-52: subgroups (exploratory) -------------------------------------------

EXPLORATORY = ("exploratory: unadjusted, not a confirmatory finding "
               "(protocol section 1)")


def subgroup_summary(found: Sequence[Pair]) -> dict[str, Any]:
    """The primary outcome and the four key outcomes in one subgroup,
    as counts and point estimates. Each subgroup has its own denominator."""
    from cnc_tending.evaluation.metrics import unsafe
    from cnc_tending.evaluation.paired import classify

    both = [p for p in found if _completed(p.a) and _completed(p.b)]
    saved = [float(p.b["cycle_time_s"]) - float(p.a["cycle_time_s"]) for p in both]
    retries = [float(p.b.get("recovery_attempts", 0))
               - float(p.a.get("recovery_attempts", 0)) for p in found]
    return {"pairs": len(found), **{k: v for k, v in classify(found).items()
                                    if k != "pairs"},
            "a_completed": sum(_completed(p.a) for p in found),
            "b_completed": sum(_completed(p.b) for p in found),
            "both_completed": len(both),
            "mean_cycle_saving_s": sum(saved) / len(saved) if saved else None,
            "mean_attempts_saved": sum(retries) / len(retries) if retries else None,
            "a_unsafe": sum(unsafe(p.a) for p in found),
            "b_unsafe": sum(unsafe(p.b) for p in found)}


def subgroups(found: Sequence[Pair], key: Any) -> dict[str, Any]:
    groups: dict[str, list[Pair]] = {}
    for p in found:
        groups.setdefault(str(key(p)), []).append(p)
    return {"status": EXPLORATORY,
            **{k: subgroup_summary(v) for k, v in sorted(groups.items())}}


def by_workpiece(found: Sequence[Pair]) -> dict[str, Any]:
    """Item 50: billets, cylinders and irregular parts, in each group and
    both together (Group B workpieces are unbalanced: protocol section 5)."""
    return {"all": subgroups(found, lambda p: p.part),
            **{g: subgroups([p for p in found if p.group == g], lambda p: p.part)
               for g in GROUPS}}


def by_scenario(found: Sequence[Pair]) -> dict[str, Any]:
    """Item 51: each of the 16 injected failure scenarios (Group B), with
    how many pairs the failure triggered under both, neither or only one
    controller (rule 2)."""
    injected = [p for p in found if p.failure]
    out = subgroups(injected, lambda p: p.failure)
    for scenario in list(out):
        if scenario == "status":
            continue
        mine = [p for p in injected if p.failure == scenario]
        out[scenario]["exposure"] = {e: sum(1 for p in mine if p.exposure == e)
                                     for e in ("both", "neither", "only_a", "only_b")}
    return out


def by_severity(found: Sequence[Pair]) -> dict[str, Any]:
    """Item 52: low, medium and high severity (Group B, 48 configurations
    each), and each scenario at each severity (3 configurations a cell)."""
    injected = [p for p in found if p.failure]
    return {"severity": subgroups(injected, lambda p: p.severity),
            "scenario_by_severity": subgroups(
                injected, lambda p: f"{p.failure} {p.severity}")}


# --- item 53: primary, secondary and exploratory; multiplicity ------------------------

PRIMARY = ("memory-hybrid-v3", "tuned-v3")
SECONDARY = (("memory-structured-v3", "tuned-v3"),
             ("memory-hybrid-v3", "memory-disabled-v3"),
             ("memory-structured-v3", "memory-disabled-v3"),
             ("memory-hybrid-v3", "memory-structured-v3"),
             ("tuned-v3", "fixed"), ("memory-structured-v3", "fixed"),
             ("memory-hybrid-v3", "fixed"), ("memory-disabled-v3", "fixed"))
ALPHA = 0.05


def holm(p_values: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    order = sorted(p_values, key=lambda k: p_values[k])
    m = len(order)
    adjusted: dict[str, float] = {}
    running = 0.0
    for i, key in enumerate(order):
        running = max(running, min(1.0, (m - i) * p_values[key]))
        adjusted[key] = running
    return {k: adjusted[k] for k in p_values}


def primary_outcome(found: Sequence[Pair]) -> dict[str, Any]:
    """The protocol's primary test: exact two-sided sign test on the
    configurations where the ordered outcome differs, and the net
    proportion (better - worse) / n with a bootstrap interval."""
    from cnc_tending.evaluation.paired import classify, outcome

    counts = classify(found)
    score = [1.0 if outcome(p) == "better" else -1.0 if outcome(p) == "worse"
             else 0.0 for p in found]
    return {**counts, "net": bootstrap_mean(score),
            "p_value": mcnemar_exact(counts["better"], counts["worse"]),
            "test": "exact two-sided sign test on discordant configurations"}


def key_outcomes(found: Sequence[Pair]) -> dict[str, Any]:
    """S1-S4 with Holm adjustment across the four."""
    s1, s2 = paired_completion(found), time_comparison(found)
    s3, s4 = retry_comparison(found), safety_comparison(found)
    raw = {"S1 completion": s1["p_value"],
           "S2 time": s2["completed_cycle_saving_s"].get("wilcoxon", {}).get(
               "p_value", 1.0),
           "S3 recovery attempts": s3["attempts_saved"].get("wilcoxon", {}).get(
               "p_value", 1.0),
           "S4 unsafe": s4["p_value"]}
    adjusted = holm(raw)
    return {"S1 completion": s1, "S2 time": s2, "S3 recovery attempts": s3,
            "S4 unsafe": s4,
            "p_values": {k: {"raw": raw[k], "holm": adjusted[k],
                             "significant": adjusted[k] < ALPHA} for k in raw}}


def comparison(records: Sequence[Record], a: str, b: str,
               role: str) -> dict[str, Any]:
    found, missing = pairs(records, a, b)
    groups = {g: [p for p in found if p.group == g] for g in GROUPS}
    triggered = [p for p in found if p.failure and p.exposure == "both"]
    return {"a": a, "b": b, "role": role, "missing": len(missing),
            "primary_outcome": primary_outcome(found),
            "key_outcomes": key_outcomes(found),
            "by_group": {g: {"primary_outcome": primary_outcome(ps),
                             "key_outcomes": key_outcomes(ps)}
                         for g, ps in groups.items() if ps},
            "sensitivity_failure_triggered_in_both": primary_outcome(triggered)}


def justified(result: Mapping[str, Any]) -> dict[str, Any]:
    """Question 9 (protocol section 2): memory justifies an experience
    database only with a meaningful benefit on at least one outcome, no
    meaningful loss on another and no safety increase."""
    k = result["key_outcomes"]
    classes = {"completion": k["S1 completion"]["practical"],
               "time per completed cycle": k["S2 time"]["completed_cycle_practical"],
               "time per completed part": k["S2 time"]["time_per_completed_part"]
               .get("practical", "not estimable"),
               "recovery attempts": k["S3 recovery attempts"]["practical"]}
    benefit = [n for n, c in classes.items() if c == "meaningful benefit"]
    loss = [n for n, c in classes.items() if c == "meaningful loss"]
    increase = bool(k["S4 unsafe"]["safety_increase"])
    return {"classes": classes, "meaningful_benefits": benefit,
            "meaningful_losses": loss, "safety_increase": increase,
            "justified": bool(benefit) and not loss and not increase}


def analyse(records: Sequence[Record]) -> dict[str, Any]:
    """The complete pre-registered analysis: the primary comparison
    (unadjusted single test), the secondary comparisons (key outcomes
    Holm-adjusted within each), and the exploratory subgroups of the
    primary pair (unadjusted, labelled)."""
    primary = comparison(records, *PRIMARY, role="primary")
    found, _ = pairs(records, *PRIMARY)
    return {
        "primary": {**primary, "memory_justified": justified(primary)},
        "secondary": [comparison(records, a, b, role="secondary")
                      for a, b in SECONDARY],
        "completion_rates": completion_rates(records),
        "exploratory": {"status": EXPLORATORY, "workpiece": by_workpiece(found),
                        "scenario": by_scenario(found),
                        "severity": by_severity(found)}}
