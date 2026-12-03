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
