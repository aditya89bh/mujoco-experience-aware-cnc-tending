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
