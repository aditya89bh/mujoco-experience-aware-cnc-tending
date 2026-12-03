"""Item 20: failure-trigger consistency across paired controllers.

Every controller of a Group B configuration gets the same failure plan:
the same scenario, severity, parameters and trigger condition, drawn
from the configuration seed's own failure streams, not from anything the
controller does. Whether and when the trigger *fires* can still differ,
because the trigger is a physical condition (a stage entry, a lifted
part, a closing jaw) that a controller's trajectory may reach at a
different time or never. Such differences are part of the result and are
recorded, not removed (rule 2).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any


def planned(record: Mapping[str, Any]) -> dict[str, Any] | None:
    """The planned failure: identical for every controller of a configuration."""
    injections = record.get("injection", {}).get("injections", [])
    if not injections:
        return None
    first = injections[0]
    return {k: first.get(k) for k in ("failure_id", "severity", "parameters",
                                      "trigger")}


def exposure(record: Mapping[str, Any]) -> dict[str, Any]:
    """What the controller was actually exposed to."""
    injections = record.get("injection", {}).get("injections", [])
    if not injections:
        return {"activated": False, "activation_time_s": None, "status": "none"}
    first = injections[0]
    return {"activated": first.get("activation_time_s") is not None,
            "activation_time_s": first.get("activation_time_s"),
            "status": first.get("status")}


def consistency(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Per configuration: whether the plans agree (they must) and how the
    exposure differs between controllers."""
    by: dict[str, dict[str, Mapping[str, Any]]] = defaultdict(dict)
    for r in records:
        if r.get("failure_id"):
            by[r["configuration"]][r["controller"]] = r
    rows = []
    for configuration, group in sorted(by.items()):
        plans = {repr(planned(r)) for r in group.values()}
        seen = {name: exposure(r) for name, r in sorted(group.items())}
        activated = {name for name, e in seen.items() if e["activated"]}
        times = [e["activation_time_s"] for e in seen.values()
                 if e["activation_time_s"] is not None]
        rows.append({"configuration": configuration,
                     "same_plan": len(plans) == 1,
                     "activated": sorted(activated),
                     "not_activated": sorted(set(seen) - activated),
                     "activation_spread_s": round(max(times) - min(times), 3)
                     if times else None,
                     "exposure": seen})
    return {"configurations": len(rows),
            "plans_differ": [r["configuration"] for r in rows if not r["same_plan"]],
            "activation_differs": [r["configuration"] for r in rows
                                   if r["activated"] and r["not_activated"]],
            "rows": rows}


def pair_exposure(a: Mapping[str, Any], b: Mapping[str, Any]) -> str:
    """For a pair of episodes: ``both``, ``neither``, ``only_a`` or ``only_b``."""
    ea, eb = exposure(a)["activated"], exposure(b)["activated"]
    if ea and eb:
        return "both"
    if not ea and not eb:
        return "neither"
    return "only_a" if ea else "only_b"
