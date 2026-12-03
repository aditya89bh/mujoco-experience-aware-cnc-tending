"""Phase 6C pilot analysis (items 34-35).

The pilot runs every controller once on the same configurations. This
module reports:

- per controller: episodes, completed, unsafe, recovery attempts, mean
  cycle time of completed episodes, and first-attempt local success per
  choice point;
- paired, per configuration: each controller against a reference
  (``memory-disabled-v3``, the same selector with retrieval off), as
  better, same or worse by ``outcome`` (safe, then completed, then
  fewer recovery attempts, then faster by more than ``TIME_MARGIN_S``);
- every decision a memory selector changed from its fallback's pick:
  the reason, the evidence, and whether that episode's outcome improved,
  stayed the same or got worse against the reference episode on the same
  configuration. An improvement that consists only of fewer recovery
  attempts is reported as ``fewer retries only``.

Nothing here reads a configuration's hidden variation (mass, friction,
jaw friction); those are listed only to describe the configurations.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from cnc_tending.analysis.strategy_compare import unsafe

REFERENCE = "memory-disabled-v3"
TIME_MARGIN_S = 2.0
CHOICES = ("grip", "carry", "insertion")
EVIDENCE_FIELDS = ("configurations", "success", "completion", "lower_bound",
                   "local_success", "local_bound", "mean_time_s")


def _attempts(record: Mapping[str, Any]) -> int:
    return int(record.get("recovery_attempts", 0))


def summary(records: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    by: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for r in records:
        by[r["option"]].append(r)
    out = {}
    for name, rows in sorted(by.items()):
        done = [r for r in rows if r.get("success")]
        out[name] = {
            "episodes": len(rows), "completed": len(done),
            "unsafe": sum(unsafe(r) for r in rows),
            "recovery_attempts": sum(_attempts(r) for r in rows),
            "mean_cycle_time_completed_s": round(
                sum(r["cycle_time_s"] for r in done) / len(done), 1) if done else None,
            "local_first_time": {c: sum(bool(r.get("local", {}).get(c, {}).get(
                "success")) for r in rows) for c in CHOICES}}
    return out


def compare_outcomes(a: Mapping[str, Any], b: Mapping[str, Any]) -> str:
    """Episode ``a`` against ``b`` on the same configuration: ``better``,
    ``same`` or ``worse``, and ``better: fewer retries only`` /
    ``worse: more retries only`` when only the recovery count differs."""
    sa, sb = not unsafe(a), not unsafe(b)
    if sa != sb:
        return "better" if sa else "worse"
    ca, cb = bool(a.get("success")), bool(b.get("success"))
    if ca != cb:
        return "better" if ca else "worse"
    if ca:
        dt = float(b["cycle_time_s"]) - float(a["cycle_time_s"])
        if abs(dt) > TIME_MARGIN_S:
            return "better" if dt > 0 else "worse"
    ra, rb = _attempts(a), _attempts(b)
    if ra != rb:
        return "better: fewer retries only" if ra < rb else "worse: more retries only"
    return "same"


def paired(records: Sequence[Mapping[str, Any]], reference: str = REFERENCE
           ) -> dict[str, dict[str, int]]:
    by: dict[str, dict[str, Mapping[str, Any]]] = defaultdict(dict)
    for r in records:
        by[r["configuration"]][r["option"]] = r
    out: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for group in by.values():
        ref = group.get(reference)
        if ref is None:
            continue
        for name, r in group.items():
            if name != reference:
                out[name][compare_outcomes(r, ref)] += 1
    return {k: dict(v) for k, v in sorted(out.items())}


def changed_decisions(records: Sequence[Mapping[str, Any]],
                      reference: str = REFERENCE) -> list[dict[str, Any]]:
    """Every decision memory changed, with the episode's paired outcome."""
    refs = {r["configuration"]: r for r in records if r["option"] == reference}
    rows = []
    for r in records:
        for e in r.get("memory", []):
            if not e.get("changed"):
                continue
            ref = refs.get(r["configuration"])
            rows.append({
                "controller": r["option"], "configuration": r["configuration"],
                "choice": e["choice"], "fallback": e["fallback"],
                "chosen": e["chosen"], "reason": e["reason"],
                "evidence": {k: {f: v.get(f) for f in EVIDENCE_FIELDS}
                             for k, v in e.get("evidence", {}).items()
                             if k in (e["fallback"], e["chosen"])},
                "outcome": compare_outcomes(r, ref) if ref else "no reference",
                "local_success": bool(r.get("local", {}).get(e["choice"], {}).get(
                    "success")),
                "reference_local_success": bool(ref and ref.get("local", {}).get(
                    e["choice"], {}).get("success")),
                "completed": bool(r.get("success")),
                "reference_completed": bool(ref and ref.get("success"))})
    return rows


def decision_counts(records: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    """Per memory controller: decisions made, changed, and why unchanged."""
    out: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in records:
        for e in r.get("memory", []):
            row = out[r["option"]]
            row["decisions"] += 1
            row["changed"] += int(bool(e.get("changed")))
            row[f"reason: {e['reason'].split(':')[0]}"] += 1
    return {k: dict(v) for k, v in sorted(out.items())}
