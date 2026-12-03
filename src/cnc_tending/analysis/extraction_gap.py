"""The F08 extraction gap: why blocked-re-entry episodes still fail.

Reads episode records of any run (Phase 6 population and validation,
Phase 6B population) and, for every episode of a given scenario, tabulates
where it ended, what was reported there and which recovery options the
controller had at that stage. Analysis only: records are read, nothing is
re-simulated, and no label reaches a policy.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from typing import Any


def scenario_of(record: Mapping[str, Any]) -> tuple[str, str, str, str]:
    """(controller or option, failure id, severity, part) of a record."""
    if "planned" in record:
        p = record["planned"]
        return (p["choice"] or "reactive", p["failure_id"], p["severity"], p["part"])
    s = record["spec"]
    return (s.get("controller", record["key"].split("|")[1]), s["failure_id"],
            s["severity"], s["part"])


def _contact(reason: str) -> str:
    found = re.search(r"unexpected contact (\S+)", reason or "")
    return found.group(1) if found else ""


def extraction_gap(runs: Mapping[str, Iterable[Mapping[str, Any]]],
                   failure_id: str = "F08") -> dict[str, Any]:
    per_run: dict[str, Any] = {}
    final_options: Counter[str] = Counter()
    final_conditions: Counter[str] = Counter()
    for name, records in runs.items():
        table: dict[str, Counter[str]] = defaultdict(Counter)
        for r in records:
            controller, fid, severity, part = scenario_of(r)
            if fid != failure_id:
                continue
            outcome = "completed" if r["success"] else f"failed at {r['failed_stage']}"
            table[f"{severity}|{outcome}"][controller] += 1
            events = [e for e in r.get("recovery_events", [])
                      if e["stage"] == r.get("failed_stage")]
            if not r["success"] and events:
                final_options[",".join(sorted({e["variant"] for e in events}))] += 1
                final_conditions[events[-1]["rationale"]] += 1
                table[f"{severity}|contact"][_contact(r["reason"]) or "none"] += 1
        per_run[name] = {k: dict(v) for k, v in sorted(table.items())}
    return {"scenario": failure_id, "per_run": per_run,
            "options_at_failed_stage": dict(final_options),
            "final_rationale": dict(final_conditions)}
