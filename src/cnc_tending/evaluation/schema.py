"""Item 22: the Phase 7 episode record.

Every record names its configuration, the controller and the version of
the code it ran, the initial conditions, the decisions, the recovery,
the disturbance and its activation, and the physical, manufacturing and
safety outcomes and their timing. ``validate`` lists what a record is
missing or has of the wrong type; the runner refuses to persist a record
that fails it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

SCHEMA_VERSION = "phase7-episode/1"
Number = (int, float)

# field: (types, which part of the specification it answers)
FIELDS: dict[str, tuple[tuple[type, ...], str]] = {
    "schema": ((str,), "record version"),
    "key": ((str,), "configuration identifier"),
    "run": ((str,), "configuration identifier"),
    "group": ((str,), "configuration identifier"),
    "configuration": ((str,), "configuration identifier"),
    "part": ((str,), "configuration identifier"),
    "seed": ((int,), "configuration identifier"),
    "controller": ((str,), "controller version"),
    "controller_fingerprint": ((str,), "controller version"),
    "selector": ((str,), "controller version"),
    "recovery": ((str,), "controller version"),
    "runner": ((str,), "controller version"),
    "variation": ((dict,), "initial physical conditions"),
    "initial_state": ((str,), "initial physical conditions"),
    "failure_id": ((str,), "disturbance"),
    "severity": ((str,), "disturbance"),
    "exception": ((str,), "manufacturing outcome"),
    "success": ((bool,), "manufacturing outcome"),
    "dropped": ((bool,), "safety outcome"),
    "recovery_attempts": ((int,), "recovery attempts"),
    "wall_time_s": (Number, "timing"),
}
# present whenever the episode ran to its end (no exception)
COMPLETE_FIELDS: dict[str, tuple[tuple[type, ...], str]] = {
    "failed_stage": ((str,), "manufacturing outcome"),
    "cycle_time_s": (Number, "timing"),
    "stages": ((list,), "timing"),
    "unintended_contacts": ((list,), "safety outcome"),
    "interlock_rejections": ((list,), "safety outcome"),
    "terminal": ((dict,), "safety outcome"),
    "max_in_hand_motion_m": (Number, "physical outcomes"),
    "seating_error_m": (Number, "physical outcomes"),
    "local": ((dict,), "physical outcomes"),
    "decisions": ((list,), "action decisions"),
    "memory": ((list,), "action decisions"),
    "selector_calls_s": ((list,), "timing"),
    "recovery_events": ((list,), "recovery attempts"),
    "injection": ((dict,), "disturbance activation"),
    "activation": ((dict,), "disturbance activation"),
}


def validate(record: Mapping[str, Any]) -> list[str]:
    problems = []
    fields = dict(FIELDS)
    if not record.get("exception"):
        fields.update(COMPLETE_FIELDS)
    for name, (types, _) in fields.items():
        if name not in record:
            problems.append(f"missing {name}")
        elif not isinstance(record[name], types) or (
                bool not in types and isinstance(record[name], bool)):
            problems.append(f"{name} is {type(record[name]).__name__}")
    if record.get("schema") not in (None, SCHEMA_VERSION):
        problems.append(f"schema {record.get('schema')}")
    if record.get("failure_id") and not record.get("exception") \
            and not isinstance(record.get("failure"), dict):
        problems.append("missing failure verdict")
    return problems
