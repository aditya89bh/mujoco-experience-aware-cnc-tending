"""Item 40: completeness of every Phase 8 run.

For each declared matrix (``docs/data/phase8_protocols.json``) this
compares the episodes the matrix declares with the records the run
wrote: how many distinct episodes have a record, how many are missing or
duplicated, and how many raised an exception or a harness error (a
collection option not valid for the part as it lay is counted apart, as
``not_applicable``). It also fingerprints the results file (SHA-256) so
a later reader can tell whether an analysis was made from the same
records. A deferred matrix is reported as deferred, with no records
expected. Analysis only: it reads records and changes nothing.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from cnc_tending.evaluation.runner import read_records

PROTOCOLS = Path("docs/data/phase8_protocols.json")
# matrix -> where its run wrote its records (a file, or a directory of jobs)
RESULTS = {
    "experiments/phase8_population.json": "results/phase8/population.jsonl",
    "experiments/phase8_population_grip.json": "results/phase8/population_grip.jsonl",
    "experiments/phase8_observation.json": "results/phase8/observation.jsonl",
    "experiments/phase8_parts.json": "results/phase8/parts.jsonl",
    "experiments/phase8_memory.json": "results/phase8/memory.jsonl",
    "experiments/phase8_multiple.json": "results/phase8/multiple.jsonl",
    "experiments/phase8_degradation.json": "results/phase8/degradation",
    "experiments/phase8_transfer.json": "results/phase8/transfer.jsonl",
}


def _files(path: Path) -> list[Path]:
    return sorted(path.glob("*.jsonl")) if path.is_dir() else [path]


def digest(path: Path) -> str | None:
    if not path.exists():
        return None
    h = hashlib.sha256()
    for f in _files(path):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def _key(r: dict[str, Any]) -> str:
    return str(r.get("key") or "|".join(
        str(r.get(k)) for k in ("sequence", "cycle", "controller")))


def _not_valid(r: dict[str, Any]) -> bool:
    e = str(r.get("exception") or "")
    return e.startswith("LookupError") and e.endswith("not valid here")


def check(matrix: str, declared: dict[str, Any],
          root: Path = Path(".")) -> dict[str, Any]:
    out: dict[str, Any] = {
        "item": declared.get("item"),
        "declared_episodes": declared.get("episodes"),
        "declared_full_episodes": declared.get("declared_full_episodes")}
    if declared.get("status", "").startswith("deferred"):
        out["status"] = "deferred"
        return out
    path = root / RESULTS[matrix]
    records = [r for f in _files(path) if f.exists() for r in read_records(f)]
    keys = Counter(_key(r) for r in records)
    episodes = len(keys)
    out.update({
        "results": RESULTS[matrix],
        "sha256": digest(path),
        "records": len(records),
        "episodes": episodes,
        "missing": max(0, int(declared.get("episodes") or 0) - episodes),
        "duplicated": sum(n - 1 for n in keys.values() if n > 1),
        # a collection option that cannot be executed on the part as it lies
        # is recorded, by design, as a LookupError "... not valid here"
        "not_applicable": sum(1 for r in records if _not_valid(r)),
        "exceptions": sum(1 for r in records
                          if r.get("exception") and not _not_valid(r)),
        "harness_errors": sum(1 for r in records if r.get("harness_error")),
    })
    # complete: every declared episode has exactly one record; exceptions
    # (an episode that was recorded but could not run) are reported beside
    out["status"] = "complete" if out["missing"] == 0 and not out["duplicated"] \
        else "incomplete"
    return out


def summary(root: Path = Path(".")) -> dict[str, Any]:
    declared = json.loads((root / PROTOCOLS).read_text())
    runs = {m: check(m, d, root) for m, d in declared.items()}
    executed = [r for r in runs.values() if r["status"] != "deferred"]
    return {"runs": runs,
            "episodes": sum(r["episodes"] for r in executed),
            "declared": sum(int(r["declared_episodes"] or 0) for r in executed),
            "exceptions": sum(r["exceptions"] for r in executed),
            "all_complete": all(r["status"] == "complete" for r in executed)}
