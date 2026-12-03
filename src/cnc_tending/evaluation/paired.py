"""Where memory helps or harms (items 36-44).

Every comparison is paired by configuration: the two controllers' episodes
on the same part, seed, variation and failure plan. Outcomes are ordered
as fixed in the protocol (section 1): safety, then completion, then
simulated time (more than 2 s), then recovery attempts. That ordering is
the Phase 6C one (``analysis.strategy_pilot.compare_outcomes``), reused
here unchanged.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from cnc_tending.analysis.strategy_pilot import TIME_MARGIN_S, compare_outcomes
from cnc_tending.evaluation.exposure import pair_exposure
from cnc_tending.evaluation.metrics import completion_metrics, unsafe

Record = Mapping[str, Any]


# --- item 36: paired comparison -------------------------------------------------

@dataclass(frozen=True)
class Pair:
    configuration: str
    a: Record
    b: Record

    @property
    def group(self) -> str:
        return str(self.a.get("group"))

    @property
    def part(self) -> str:
        return str(self.a.get("part"))

    @property
    def failure(self) -> str:
        return str(self.a.get("failure_id") or "")

    @property
    def severity(self) -> str:
        return str(self.a.get("severity") or "")

    @property
    def exposure(self) -> str:
        """Group B: whether the failure triggered under both, neither or one."""
        return pair_exposure(self.a, self.b) if self.failure else "none"


def by_configuration(records: Sequence[Record]) -> dict[str, dict[str, Record]]:
    out: dict[str, dict[str, Record]] = defaultdict(dict)
    for r in records:
        if r["controller"] in out[r["configuration"]]:
            raise ValueError(f"two records for {r['configuration']} {r['controller']}")
        out[r["configuration"]][r["controller"]] = r
    return dict(out)


def pairs(records: Sequence[Record], a: str, b: str) -> tuple[list[Pair], list[str]]:
    """The pairs of ``a`` against ``b``, and the configurations where one
    of the two is missing (reported, never imputed)."""
    found, missing = [], []
    for configuration, group in sorted(by_configuration(records).items()):
        if a in group and b in group:
            found.append(Pair(configuration, group[a], group[b]))
        elif a in group or b in group:
            missing.append(configuration)
    return found, missing


# --- item 37: better, equal, worse ----------------------------------------------

def decided_by(a: Record, b: Record) -> str:
    """Which criterion of the ordering separates ``a`` from ``b``."""
    if unsafe(a) != unsafe(b):
        return "safety"
    ca, cb = completion_metrics(a)["completed"], completion_metrics(b)["completed"]
    if ca != cb:
        return "completion"
    if ca and abs(float(a["cycle_time_s"]) - float(b["cycle_time_s"])) > TIME_MARGIN_S:
        return "time"
    if int(a.get("recovery_attempts", 0)) != int(b.get("recovery_attempts", 0)):
        return "retries"
    return "same"


def outcome(pair: Pair) -> str:
    """``better``, ``same`` or ``worse`` for ``a`` (the protocol's primary
    outcome: a difference in recovery attempts alone counts)."""
    found = compare_outcomes(pair.a, pair.b)
    return found.split(":")[0]


def classify(found: Sequence[Pair]) -> dict[str, Any]:
    """Counts of better, same and worse, and which criterion decided them."""
    rows = Counter(outcome(p) for p in found)
    criteria = Counter(f"{outcome(p)}: {decided_by(p.a, p.b)}" for p in found
                       if outcome(p) != "same")
    return {"pairs": len(found), "better": rows["better"], "same": rows["same"],
            "worse": rows["worse"], "decided_by": dict(sorted(criteria.items()))}


def compare(records: Sequence[Record], a: str, b: str) -> dict[str, Any]:
    found, missing = pairs(records, a, b)
    return {"a": a, "b": b, **classify(found), "missing": missing,
            "rows": [{"configuration": p.configuration, "outcome": outcome(p),
                      "decided_by": decided_by(p.a, p.b), "exposure": p.exposure}
                     for p in found]}


# --- item 38: changed decisions -------------------------------------------------

CHOICES = ("grip", "carry", "insertion")


def first_decisions(r: Record) -> dict[str, str]:
    """The option first executed at each choice point (a choice point can be
    decided again after a recovery; the first decision is compared)."""
    out: dict[str, str] = {}
    for d in r.get("decisions", []):
        out.setdefault(str(d.get("choice")), str(d.get("chosen", {}).get("name")))
    return out


def changed_decisions(records: Sequence[Record], memory: str,
                      references: Sequence[str] = ("memory-disabled-v3", "tuned-v3")
                      ) -> list[dict[str, Any]]:
    """Every decision where ``memory`` overrode its fallback (reactive-v3)
    pick, with the episode's paired outcome against each reference and the
    first-attempt result of that choice point in both episodes.

    The paired outcome is the whole episode's: a changed decision is
    *associated* with it, not shown to have caused it (item 44 separates
    episodes with more than one change)."""
    rows = []
    for configuration, group in sorted(by_configuration(records).items()):
        r = group.get(memory)
        if r is None:
            continue
        changes = [e for e in r.get("memory", []) if e.get("changed")]
        for e in changes:
            choice = str(e["choice"])
            row: dict[str, Any] = {
                "configuration": configuration, "controller": memory,
                "group": r.get("group"), "part": r.get("part"),
                "failure": r.get("failure_id") or "", "choice": choice,
                "fallback": e["fallback"], "chosen": e["chosen"],
                "reason": e.get("reason", ""),
                "changes_in_episode": len(changes),
                "local_success": bool(r.get("local", {}).get(choice, {})
                                      .get("success"))}
            for name in references:
                ref = group.get(name)
                if ref is None:
                    row[f"vs {name}"] = "missing"
                    continue
                row[f"vs {name}"] = outcome(Pair(configuration, r, ref))
                row[f"{name} option"] = first_decisions(ref).get(choice)
                row[f"{name} local_success"] = bool(ref.get("local", {}).get(
                    choice, {}).get("success"))
            rows.append(row)
    return rows


def differing_decisions(records: Sequence[Record], a: str, b: str
                        ) -> list[dict[str, Any]]:
    """Every choice point where ``a`` and ``b`` executed different options
    on the same configuration (whatever the reason), with the pair's
    outcome."""
    found, _ = pairs(records, a, b)
    rows = []
    for pair in found:
        da, db = first_decisions(pair.a), first_decisions(pair.b)
        differing = [c for c in CHOICES if c in da and c in db and da[c] != db[c]]
        for choice in differing:
            rows.append({"configuration": pair.configuration, "part": pair.part,
                         "group": pair.group, "failure": pair.failure,
                         "choice": choice, a: da[choice], b: db[choice],
                         "differences_in_episode": len(differing),
                         "outcome": outcome(pair),
                         "decided_by": decided_by(pair.a, pair.b)})
    return rows


def summarise_changes(rows: Sequence[Mapping[str, Any]], against: str
                      ) -> dict[str, dict[str, int]]:
    """Per change (choice: fallback -> chosen): counts of the paired
    outcome against ``against``."""
    out: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        key = f"{row['choice']}: {row['fallback']} -> {row['chosen']}"
        out[key][str(row.get(f"vs {against}"))] += 1
        out["all changed decisions"][str(row.get(f"vs {against}"))] += 1
    return {k: dict(sorted(v.items())) for k, v in sorted(out.items())}


# --- items 39-41: decisions at each choice point ------------------------------

def choice_table(records: Sequence[Record], a: str, b: str, choice: str,
                 extra: Any = None, where: Any = None) -> dict[str, Any]:
    """At one choice point: for each combination of the options ``a`` and
    ``b`` first executed on the same configuration, the number of pairs,
    the first-attempt success of that choice point for each, and the
    paired episode outcomes. ``extra(record)`` adds per-episode measures
    averaged per side; ``where(pair)`` restricts the pairs."""
    found, _ = pairs(records, a, b)
    cells: dict[str, dict[str, Any]] = {}
    for pair in found:
        if where is not None and not where(pair):
            continue
        oa = first_decisions(pair.a).get(choice)
        ob = first_decisions(pair.b).get(choice)
        if oa is None or ob is None:
            continue
        cell = cells.setdefault(f"{oa} vs {ob}", {
            "pairs": 0, "same_option": oa == ob, f"{a} first_time": 0,
            f"{b} first_time": 0, "outcomes": Counter(), "extra": defaultdict(list)})
        cell["pairs"] += 1
        cell[f"{a} first_time"] += bool(pair.a.get("local", {}).get(choice, {})
                                        .get("success"))
        cell[f"{b} first_time"] += bool(pair.b.get("local", {}).get(choice, {})
                                        .get("success"))
        cell["outcomes"][outcome(pair)] += 1
        if extra is not None:
            for side, r in ((a, pair.a), (b, pair.b)):
                for key, value in extra(r).items():
                    if value is not None:
                        cell["extra"][f"{side} {key}"].append(float(value))
    out = {}
    for key, cell in sorted(cells.items()):
        cell["outcomes"] = dict(sorted(cell["outcomes"].items()))
        cell["extra"] = {k: sum(v) / len(v) for k, v in sorted(cell["extra"].items())}
        out[key] = cell
    differing = [c for c in out.values() if not c["same_option"]]
    return {"choice": choice, "a": a, "b": b, "cells": out,
            "pairs_with_different_options": sum(c["pairs"] for c in differing),
            "outcomes_where_options_differ": dict(sum(
                (Counter(c["outcomes"]) for c in differing), Counter()))}


def grip_comparison(records: Sequence[Record], a: str = "memory-hybrid-v3",
                    b: str = "tuned-v3") -> dict[str, Any]:
    """Item 39: grasp positions and orientations (grip options are offsets,
    depths, tilts and closing directions), with grasp attempts and failed
    grasps per side."""
    from cnc_tending.evaluation.metrics import grip_metrics

    def extra(r: Record) -> dict[str, Any]:
        g = grip_metrics(r)
        return {"grasp_attempts": g["grasp_attempts"],
                "failed_grasps": g["failed_grasps"], "carry_slip_m": g["carry_slip_m"]}
    return choice_table(records, a, b, "grip", extra)


HIGH_SLIP_M = 0.001   # reactive-v3's lift-slip level for the cautious carry (read only)


def lift_slip(r: Record) -> float | None:
    """The lift slip the controller measured before deciding the carry."""
    for d in r.get("decisions", []):
        if d.get("choice") == "carry":
            value = d.get("context", {}).get("lift_slip_m")
            return None if value is None else float(value)
    return None


def high_slip_billet(pair: Pair) -> bool:
    """Phase 6C's case: a billet whose lift slip exceeded 1 mm in either
    episode (the condition under which reactive-v3, and so tuned-v3, carry
    at the validated speed)."""
    slips = [s for s in (lift_slip(pair.a), lift_slip(pair.b)) if s is not None]
    return pair.part == "billet" and any(s > HIGH_SLIP_M for s in slips)


def carry_comparison(records: Sequence[Record], a: str = "memory-hybrid-v3",
                     b: str = "tuned-v3") -> dict[str, Any]:
    """Item 40: carry speed and acceleration, overall and on high-slip
    billets, with transport time, carry slip, drops and cycle time."""
    from cnc_tending.evaluation.metrics import transport_metrics

    def extra(r: Record) -> dict[str, Any]:
        t = transport_metrics(r)
        return {"carry_speed_m_s": t["carry_speed_m_s"],
                "transport_duration_s": t["transport_duration_s"],
                "max_in_hand_motion_m": t["max_in_hand_motion_m"],
                "dropped": float(t["dropped"]),
                "cycle_time_s": r.get("cycle_time_s") if r.get("success") else None}
    return {"all": choice_table(records, a, b, "carry", extra),
            "high_slip_billets": choice_table(records, a, b, "carry", extra,
                                              where=high_slip_billet)}


def insertion_comparison(records: Sequence[Record], a: str = "memory-hybrid-v3",
                         b: str = "tuned-v3") -> dict[str, Any]:
    """Item 41: insertion methods (nominal or staged), per workpiece, with
    first-attempt seating, insertion attempts, seating error and recovery
    attempts per side. tuned-v3 always inserts staged; memory chooses."""
    from cnc_tending.evaluation.metrics import insertion_metrics

    def extra(r: Record) -> dict[str, Any]:
        i = insertion_metrics(r)
        return {"insertion_attempts": i["insertion_attempts"],
                "seating_error_m": i["seating_error_m"],
                "recovery_attempts": r.get("recovery_attempts")}
    parts = sorted({str(r.get("part")) for r in records})
    return {"all": choice_table(records, a, b, "insertion", extra),
            **{part: choice_table(records, a, b, "insertion", extra,
                                  where=lambda pair, part=part: pair.part == part)
               for part in parts}}


# --- item 42: abstention -------------------------------------------------------

def abstentions(records: Sequence[Record], memory: str = "memory-hybrid-v3",
                reference: str = "tuned-v3") -> dict[str, Any]:
    """Every decision where ``memory`` did not override its fallback:
    ``abstained`` (no alternative had evidence from enough independent
    configurations) or ``kept`` (the evidence did not favour another
    option). For each, whether ``reference`` executed a different option
    there and, if so, the paired episode outcome:

    - reference chose differently and memory's episode was worse: a
      possibly missed opportunity;
    - reference chose differently and memory's episode was better: the
      fallback served better than the reference's choice (memory's
      restraint avoided nothing by itself, but lost nothing);
    - same option, or no difference in outcome: no consequence.
    Outcomes are whole-episode and associated with, not caused by, the
    decision."""
    from cnc_tending.evaluation.metrics import memory_decisions

    rows = []
    for configuration, group in sorted(by_configuration(records).items()):
        r, ref = group.get(memory), group.get(reference)
        if r is None or ref is None:
            continue
        theirs = first_decisions(ref)
        seen: set[str] = set()
        for d in memory_decisions(r):
            if d["changed"] or d["kind"] not in ("abstained", "kept") \
                    or d["choice"] in seen:
                continue
            seen.add(d["choice"])
            other = theirs.get(d["choice"])
            result = outcome(Pair(configuration, r, ref))
            if other is None or other == d["executed"]:
                verdict = "same option as reference"
            elif result == "worse":
                verdict = "possibly missed opportunity"
            elif result == "better":
                verdict = "fallback did better than the reference option"
            else:
                verdict = "different option, same outcome"
            rows.append({"configuration": configuration, "part": r.get("part"),
                         "choice": d["choice"], "kind": d["kind"],
                         "executed": d["executed"], f"{reference} option": other,
                         "options_with_evidence": d["options_with_evidence"],
                         "outcome": result, "verdict": verdict})
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        counts[f"{row['choice']} {row['kind']}"][row["verdict"]] += 1
    return {"memory": memory, "reference": reference, "decisions": len(rows),
            "by_choice": {k: dict(sorted(v.items()))
                          for k, v in sorted(counts.items())},
            "rows": rows}


# --- item 43: learning from unsuccessful experience -------------------------------

def failure_evidence(records: Sequence[Record], memory: str = "memory-hybrid-v3",
                     reference: str = "memory-disabled-v3") -> dict[str, Any]:
    """Changes memory made *away* from its fallback because the stored
    experience of the fallback was unsuccessful (``more reliable``: the
    alternative's lower bound beat the fallback's recorded success), judged
    against ``reference``, which executes the fallback without memory:

    - avoided an ineffective action: in the reference episode the fallback
      did not succeed first time at that choice point, and memory's episode
      was better or the same;
    - premature abandonment: the fallback succeeded first time in the
      reference episode and memory's episode was worse;
    - otherwise: no clear consequence.
    The stored success of the fallback and of the chosen option are kept
    with each row."""
    rows = []
    for row in changed_decisions(records, memory, (reference,)):
        if not str(row["reason"]).startswith("more reliable"):
            continue
        result = row[f"vs {reference}"]
        fallback_ok = row.get(f"{reference} local_success")
        if result == "missing":
            verdict = "no reference"
        elif fallback_ok is False and result in ("better", "same"):
            verdict = "avoided an ineffective action"
        elif fallback_ok and result == "worse":
            verdict = "premature abandonment"
        else:
            verdict = "no clear consequence"
        rows.append({**row, "verdict": verdict})
    _attach_evidence(records, memory, rows)
    counts = Counter(r["verdict"] for r in rows)
    return {"memory": memory, "reference": reference, "changes": len(rows),
            "verdicts": dict(sorted(counts.items())), "rows": rows}


def _attach_evidence(records: Sequence[Record], memory: str,
                     rows: list[dict[str, Any]]) -> None:
    explanations = {(r["configuration"], e["choice"]): e for r in records
                    if r["controller"] == memory for e in r.get("memory", [])
                    if e.get("changed")}
    for row in rows:
        e = explanations.get((row["configuration"], row["choice"]), {})
        evidence = e.get("evidence", {})
        for side in ("fallback", "chosen"):
            v = evidence.get(row[side], {})
            row[f"{side} stored_success"] = v.get("success")
            row[f"{side} stored_configurations"] = v.get("configurations")


# --- item 44: episodes with several changed decisions ------------------------------

def attribution(records: Sequence[Record], memory: str = "memory-hybrid-v3",
                reference: str = "tuned-v3") -> dict[str, Any]:
    """Changed decisions counted by episode, not by decision.

    An episode in which memory changed one decision is attributed to that
    choice point (still an association). An episode in which it changed
    several is reported once, under the combination of choice points,
    and is not split between them: its decisions are not independent
    experiments."""
    by_episode: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in changed_decisions(records, memory, (reference,)):
        by_episode[str(row["configuration"])].append(row)
    single: dict[str, Counter[str]] = defaultdict(Counter)
    multiple: dict[str, Counter[str]] = defaultdict(Counter)
    for rows in by_episode.values():
        result = str(rows[0][f"vs {reference}"])
        if len(rows) == 1:
            single[f"{rows[0]['choice']}: {rows[0]['fallback']} -> "
                   f"{rows[0]['chosen']}"][result] += 1
        else:
            multiple[" + ".join(sorted(str(r["choice"]) for r in rows))][result] += 1
    decisions = sum(len(rows) for rows in by_episode.values())
    return {"memory": memory, "reference": reference,
            "changed_decisions": decisions, "episodes_with_changes": len(by_episode),
            "episodes_with_one_change": sum(len(r) == 1 for r in by_episode.values()),
            "episodes_with_several_changes": sum(len(r) > 1
                                                 for r in by_episode.values()),
            "single_change": {k: dict(sorted(v.items()))
                              for k, v in sorted(single.items())},
            "several_changes": {k: dict(sorted(v.items()))
                                for k, v in sorted(multiple.items())},
            "episode_outcomes": dict(sorted(Counter(
                str(rows[0][f"vs {reference}"]) for rows in by_episode.values()
            ).items()))}
