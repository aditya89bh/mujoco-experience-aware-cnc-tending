"""Phase 7 performance measures (items 26-35).

Each ``*_metrics`` function reads one episode record (``evaluation.runner``)
and returns plain values; ``summarise`` aggregates any of them per
controller. Definitions follow the frozen protocol (section 6) and keep
the existing success and safety definitions: completion is the cycle's
own ``success`` and unsafe is ``analysis.strategy_compare.unsafe``.
Nothing here reads a configuration's hidden variation.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

Record = Mapping[str, Any]


def _number(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _mean(values: Iterable[float | None]) -> float | None:
    found = [v for v in values if v is not None]
    return sum(found) / len(found) if found else None


def summarise(records: Sequence[Record], measure: Callable[[Record], dict[str, Any]],
              by: str = "controller") -> dict[str, dict[str, Any]]:
    """Per controller (or another record field): for a true/false value
    the count and rate, for a number the sum, mean and count of episodes
    that have it, and for text the count of each non-empty value."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        groups[str(r.get(by))].append(measure(r))
    out: dict[str, dict[str, Any]] = {}
    for name, rows in sorted(groups.items()):
        row: dict[str, Any] = {"episodes": len(rows)}
        for key in rows[0]:
            values = [x.get(key) for x in rows]
            if all(isinstance(v, bool) for v in values):
                count = sum(1 for v in values if v)
                row[key] = count
                row[f"{key}_rate"] = count / len(values)
            elif all(v is None or isinstance(v, (int, float)) for v in values):
                found = [float(v) for v in values if v is not None]
                row[f"{key}_sum"] = sum(found)
                row[f"{key}_mean"] = sum(found) / len(found) if found else None
                row[f"{key}_n"] = len(found)
            elif all(isinstance(v, str) for v in values):
                counts: dict[str, int] = defaultdict(int)
                for v in values:
                    if v:
                        counts[v] += 1
                row[key] = dict(sorted(counts.items()))
        out[name] = row
    return out


# --- item 26: manufacturing completion ----------------------------------------

def completion_metrics(r: Record) -> dict[str, Any]:
    """``completed`` is the cycle's ``success``: every stage passed,
    including the grasp, machining and placement verifications.
    ``verified_at_rest`` is the settled end-state check made after the
    cycle; a disagreement between the two is reported, not resolved."""
    exception = bool(r.get("exception"))
    completed = bool(r.get("success")) and not exception
    at_rest = bool(r.get("terminal", {}).get("manufacturing_completed"))
    return {"completed": completed, "verified_at_rest": at_rest,
            "verification_disagrees": completed != at_rest and not exception,
            "exception": exception,
            "failed_stage": "" if completed else (
                "exception" if exception else str(r.get("failed_stage") or "unknown"))}


# --- item 27: manufacturing time ----------------------------------------------

def time_metrics(r: Record) -> dict[str, Any]:
    """Simulated seconds. A successful cycle's time and the time spent in
    an unsuccessful episode are kept apart; an episode that ended in an
    exception has no simulated time."""
    t = _number(r.get("cycle_time_s"))
    done = completion_metrics(r)["completed"]
    return {"cycle_time_s": t,
            "completed_cycle_time_s": t if done else None,
            "unsuccessful_time_s": None if done else t}


def time_per_completed_part(records: Sequence[Record]) -> dict[str, dict[str, Any]]:
    """All simulated time of a controller's episodes divided by its
    completions: the cost of a part including the time lost in failures."""
    out: dict[str, dict[str, Any]] = {}
    for name, row in summarise(records, time_metrics).items():
        done = summarise([r for r in records if str(r.get("controller")) == name],
                         completion_metrics)[name]["completed"]
        total = row["cycle_time_s_sum"]
        out[name] = {"total_time_s": total, "completed": done,
                     "completed_time_s": row["completed_cycle_time_s_sum"],
                     "unsuccessful_time_s": row["unsuccessful_time_s_sum"],
                     "time_per_completed_part_s": total / done if done else None}
    return out


# --- item 28: recovery time ---------------------------------------------------

NOT_ATTEMPTS = (None, "escalate", "safe_stop")


def _bursts(r: Record) -> list[dict[str, Any]]:
    """One entry per failed stage: when it failed, the recovery events that
    followed it, and when the cycle resumed (the next stage record), if it
    did."""
    stages = list(r.get("stages", []))
    events = list(r.get("recovery_events", []))
    out = []
    for i, st in enumerate(stages):
        if st.get("ok"):
            continue
        failed_s = float(st["end_s"])
        following = stages[i + 1] if i + 1 < len(stages) else None
        until = float(following["start_s"]) if following else math.inf
        mine = [e for e in events if e.get("result") and failed_s - 1e-9
                <= float(e["result"]["start_s"]) < until + 1e-9]
        out.append({"stage": st["stage"], "failed_s": failed_s, "events": mine,
                    "resumed_s": float(following["start_s"]) if following else None})
    return out


def recovery_time_metrics(r: Record) -> dict[str, Any]:
    """Simulated seconds.

    - detection: from the injected failure's activation to its first
      symptom (Group B, the failure evaluator's latency); a fault-free
      episode has no injected failure to detect;
    - planning: recovery planning takes no simulated time, and its wall
      time is not separable from execution in the frozen controller, so it
      is not reported (no measurement is invented);
    - execution: the summed duration of the recovery actions;
    - until resumed: from a stage failing to the cycle resuming, summed
      over the failures from which it resumed.
    """
    bursts = _bursts(r)
    failure = r.get("failure") or {}
    execution = sum(float(e["result"]["end_s"]) - float(e["result"]["start_s"])
                    for b in bursts for e in b["events"])
    resumed = [b["resumed_s"] - b["failed_s"] for b in bursts
               if b["resumed_s"] is not None]
    return {"stage_failures": len(bursts),
            "resumed_failures": len(resumed),
            "detection_latency_s": _number(failure.get("detection_latency_s")),
            "recovery_execution_s": execution if bursts else None,
            "time_until_resumed_s": sum(resumed) if resumed else None}


# --- item 29: recovery attempts -----------------------------------------------

def attempt_metrics(r: Record) -> dict[str, Any]:
    """``attempts`` is the frozen Phase 6C count (every recovery action but
    escalation and safe stop), the protocol's recovery-attempt outcome.

    - successful: the action finished and its postcondition was measured
      (``verified``);
    - unsuccessful: started but not finished, or finished without its
      postcondition (``attempted``, ``completed``);
    - rejected: its preconditions failed and nothing was done;
    - repeated: the same action variant at the same stage as an earlier
      attempt in the episode;
    - unnecessary: attempts after a stage failure from which the cycle did
      not resume (recovery work that did not get the part made);
    - escalations: escalation or safe-stop decisions.
    """
    attempts = [e for e in r.get("recovery_events", [])
                if e.get("action") not in NOT_ATTEMPTS]
    status = [str((e.get("result") or {}).get("status", "")) for e in attempts]
    seen: set[tuple[str, str]] = set()
    repeated = 0
    for e in attempts:
        key = (str(e.get("stage")), str(e.get("variant") or e.get("action")))
        repeated += key in seen
        seen.add(key)
    unresumed = sum(1 for b in _bursts(r) if b["resumed_s"] is None
                    for e in b["events"] if e.get("action") not in NOT_ATTEMPTS)
    return {"attempts": int(r.get("recovery_attempts", len(attempts))),
            "successful_attempts": status.count("verified"),
            "unsuccessful_attempts": status.count("attempted") + status.count(
                "completed"),
            "rejected_attempts": status.count("rejected"),
            "repeated_attempts": repeated,
            "unnecessary_attempts": unresumed,
            "escalations": sum(1 for e in r.get("recovery_events", [])
                               if e.get("action") in ("escalate", "safe_stop"))}


# --- item 30: gripping --------------------------------------------------------

CARRY_STAGES = ("acquire_workpiece", "verify_grasp", "prepare_machine",
                "transport_to_machine", "align_with_fixture")
SLIP_NOTED_M = 0.001   # the lift slip reactive-v3 reacts to (descriptive only)


def _stage_records(r: Record, names: Sequence[str]) -> list[Mapping[str, Any]]:
    return [s for s in r.get("stages", []) if s.get("stage") in names]


def _max_step(r: Record, names: Sequence[str], field: str) -> float | None:
    values = [_number(step.get(field)) for s in _stage_records(r, names)
              for step in s.get("steps", [])]
    found = [v for v in values if v is not None]
    return max(found) if found else None


def grip_metrics(r: Record) -> dict[str, Any]:
    """Grasps of the raw part at the input (the unloading regrasp is part
    of the shared cycle, not a choice point, and is not counted here)."""
    acquire = _stage_records(r, ("acquire_workpiece",))
    verify = _stage_records(r, ("verify_grasp",))
    retries = sum(1 for e in r.get("recovery_events", [])
                  if e.get("action") in ("retry_grasp", "regrasp")
                  and e.get("stage") in ("acquire_workpiece", "verify_grasp"))
    lost = any("not held" in str(s.get("reason", "")) for s in r.get("stages", []))
    slip = _max_step(r, CARRY_STAGES, "slip_m")
    return {"grip_first_attempt": bool(r.get("local", {}).get("grip", {})
                                       .get("success")),
            "grasp_attempts": len(acquire) + retries,
            "successful_grasps": sum(1 for s in acquire if s.get("ok")),
            "failed_grasps": sum(1 for s in acquire if not s.get("ok"))
            + sum(1 for s in verify if not s.get("ok")),
            "carry_slip_m": slip,
            "slip_noted": slip is not None and slip > SLIP_NOTED_M,
            "loss_of_grasp": lost or bool(r.get("dropped"))}


# --- item 31: transportation --------------------------------------------------

TRANSPORT_STAGES = ("transport_to_machine", "align_with_fixture")


def _decision(r: Record, choice: str) -> Mapping[str, Any] | None:
    found: list[Mapping[str, Any]] = [d for d in r.get("decisions", [])
                                      if d.get("choice") == choice]
    return found[0] if found else None


def transport_metrics(r: Record) -> dict[str, Any]:
    """The carry to the machine. ``fixed`` makes no decision: it carries at
    the original nominal speed, reported as ``nominal (fixed cycle)``."""
    d = _decision(r, "carry")
    params = (d or {}).get("chosen", {}).get("parameters", {})
    first: dict[str, Mapping[str, Any]] = {}
    for s in _stage_records(r, TRANSPORT_STAGES):
        first.setdefault(s["stage"], s)
    duration = sum((float(s["end_s"]) - float(s["start_s"]) for s in first.values()),
                   0.0)
    return {"carry_option": str((d or {}).get("chosen", {}).get("name",
                                "nominal (fixed cycle)" if not r.get(
                                    "decisions") else "not reached")),
            "carry_speed_m_s": _number(params.get("speed_m_s")),
            "carry_acceleration_m_s2": _number(params.get("acceleration_m_s2")),
            "carry_first_attempt": bool(r.get("local", {}).get("carry", {})
                                        .get("success")),
            "transport_duration_s": duration if first else None,
            "max_in_hand_motion_m": _number(r.get("max_in_hand_motion_m")),
            "dropped": bool(r.get("dropped"))}


# --- item 32: fixture insertion -----------------------------------------------

def insertion_metrics(r: Record) -> dict[str, Any]:
    """Seating in the vise and clamping. Seating is verified by the
    cycle's ``verify_seating`` step (position and orientation within
    tolerance) before the clamp; the alignment error is that step's
    measured position error."""
    seats = _stage_records(r, ("seat_workpiece",))
    reseats = sum(1 for e in r.get("recovery_events", [])
                  if e.get("action") == "reseat")
    verified = [step for s in seats for step in s.get("steps", [])
                if step.get("name") == "verify_seating"]
    d = _decision(r, "insertion")
    return {"insertion_option": str((d or {}).get("chosen", {}).get(
                "name", "nominal (fixed cycle)" if not r.get("decisions")
                else "not reached")),
            "seated_first_attempt": bool(r.get("local", {}).get("insertion", {})
                                         .get("success")),
            "insertion_attempts": len(seats) + reseats,
            "seating_verified": bool(verified) and bool(verified[-1].get("ok")),
            "seating_error_m": _number(r.get("seating_error_m")),
            "unwanted_contacts": len(r.get("unintended_contacts", []))}


# --- item 33: safety ----------------------------------------------------------

def unsafe(r: Record) -> bool:
    """The existing definition (``analysis.strategy_compare.unsafe``): the
    part was dropped or the episode ended in an unsafe stop."""
    return bool(r.get("dropped")) or r.get("terminal", {}).get(
        "category") == "unsafe_stop"


def safety_metrics(r: Record) -> dict[str, Any]:
    """``interlock_rejections`` are commands the machine interlocks
    refused (the interlock working); an interlock *violation* would appear
    as a problem in the terminal safe-state check, counted in
    ``unsafe_end_state``."""
    terminal = r.get("terminal", {})
    return {"unsafe": unsafe(r), "dropped": bool(r.get("dropped")),
            "collisions": len(r.get("unintended_contacts", [])),
            "collision_episode": bool(r.get("unintended_contacts")),
            "interlock_rejections": len(r.get("interlock_rejections", [])),
            "unsafe_termination": terminal.get("category") == "unsafe_stop",
            "unsafe_end_state": bool([p for p in terminal.get("problems", [])
                                      if p != "part was dropped"]),
            "safe_escalation": terminal.get("category") == "safe_stop",
            "terminal_category": str(terminal.get("category") or (
                "exception" if r.get("exception") else "unknown"))}


# --- item 34: memory decisions ------------------------------------------------

MIN_CONFIGURATIONS = 3      # the frozen selectors' evidence threshold (read only)


def decision_kind(reason: str) -> str:
    """The memory selector's reason, as one of: ``no memory`` (retrieval
    returned nothing), ``abstained`` (no alternative had evidence from
    enough independent configurations), ``kept`` (evidence did not favour
    another option), ``changed: more reliable``, ``changed: faster``."""
    if reason.startswith("no memory"):
        return "no memory"
    if reason.startswith("no alternative"):
        return "abstained"
    if reason.startswith("more reliable"):
        return "changed: more reliable"
    if reason.startswith("faster"):
        return "changed: faster"
    return "kept"


def memory_decisions(r: Record) -> list[dict[str, Any]]:
    """One row per memory decision, joined to the executed decision."""
    executed = {d.get("choice"): d for d in r.get("decisions", [])}
    rows = []
    for e in r.get("memory", []):
        evidence = e.get("evidence", {})
        relevant = [k for k, v in evidence.items()
                    if (v.get("configurations") or 0) >= MIN_CONFIGURATIONS]
        d = executed.get(e["choice"], {})
        chosen = d.get("chosen", {})
        rows.append({
            "choice": e["choice"], "fallback": e["fallback"],
            "memory_choice": e["chosen"], "executed": chosen.get("name"),
            "changed": bool(e.get("changed")),
            "kind": decision_kind(str(e.get("reason", ""))),
            "reason": e.get("reason", ""),
            "retrieval_attempted": True,
            "experiences_found": sum(int(v.get("support") or 0)
                                     for v in evidence.values()),
            "options_with_evidence": len(relevant),
            "fallback_has_evidence": e["fallback"] in relevant,
            "offered": len(d.get("offered", [])), "valid": len(d.get("valid", [])),
            "safety_rejected": sorted(d.get("rejected", {})),
            "parameters": chosen.get("parameters", {})})
    return rows


def memory_metrics(r: Record) -> dict[str, Any]:
    """Per episode. A changed option is always a change of action
    parameters (each option is a parameter set); memory chooses only among
    options the safety validation accepted, so a validation rejection
    never reaches execution."""
    rows = memory_decisions(r)
    kinds = [row["kind"] for row in rows]
    return {"memory_decisions": len(rows),
            "retrievals_with_evidence": sum(row["experiences_found"] > 0
                                            for row in rows),
            "abstentions": kinds.count("abstained"),
            "kept_fallback": kinds.count("kept"),
            "no_memory": kinds.count("no memory"),
            "changed_decisions": sum(row["changed"] for row in rows),
            "changed_reliable": kinds.count("changed: more reliable"),
            "changed_faster": kinds.count("changed: faster"),
            "executed_as_chosen": all(row["executed"] == row["memory_choice"]
                                      for row in rows),
            "options_rejected_by_validation": sum(len(row["safety_rejected"])
                                                  for row in rows)}


# --- item 35: computational overhead ------------------------------------------

def overhead_metrics(r: Record) -> dict[str, Any]:
    """Wall-clock seconds, kept apart from simulated manufacturing time.
    ``decision_wall_s`` is the time inside the selector's ``choose``: for
    the memory controllers it holds retrieval, ranking and the decision
    rule together (they are not separable without instrumenting the
    frozen selector); for tuned-v3 it is the rule alone. The fixed cycle
    makes no decision."""
    calls = [float(c) for c in r.get("selector_calls_s", [])]
    return {"decision_wall_s": sum(calls) if calls else None,
            "decision_wall_max_s": max(calls) if calls else None,
            "decisions_timed": len(calls),
            "episode_wall_s": _number(r.get("wall_time_s"))}


def decision_overhead(records: Sequence[Record], baseline: str = "tuned-v3"
                      ) -> dict[str, dict[str, Any]]:
    """Mean wall time per decision of each controller, and the extra over
    ``baseline``'s decision rule."""
    per: dict[str, list[float]] = defaultdict(list)
    for r in records:
        per[str(r.get("controller"))] += [float(c) for c in r.get("selector_calls_s",
                                                                   [])]
    base = _mean(per.get(baseline, []))
    out = {}
    for name, calls in sorted(per.items()):
        mean = _mean(calls)
        out[name] = {"decisions": len(calls), "mean_decision_ms":
                     None if mean is None else 1e3 * mean,
                     "max_decision_ms": 1e3 * max(calls) if calls else None,
                     "extra_over_baseline_ms": None if mean is None or base is None
                     else 1e3 * (mean - base)}
    return out


def store_footprint(path: str = "docs/data/phase6c_store_population_1.sqlite"
                    ) -> dict[str, Any]:
    """The memory database the memory controllers need: file size and
    entries."""
    from pathlib import Path

    from cnc_tending.evaluation import stores

    return {"path": path, "bytes": Path(path).stat().st_size,
            "entries": stores.ENTRIES}
