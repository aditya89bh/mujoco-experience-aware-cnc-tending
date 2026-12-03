"""The Phase 7 memory store, frozen (item 04).

One store is evaluated: the Phase 6C population store (strategy-store/1),
built once from population-1 (150 episodes on 6c-population seeds
6200-6599) and never rebuilt. A byte-identical copy is committed as
``docs/data/phase6c_store_population_1.sqlite``, so the evaluation does
not depend on an untracked results directory. The copy was checked
against the original by file digest.

- schema: the existing memory adapter's SQLite tables (states, actions,
  outcomes, metadata_records, experiences); entries of kind
  ``strategy_choice``;
- entries: 450 (150 per choice point: grip, carry, insertion);
- partitions: 6c-population only;
- content fingerprint: ``store_fingerprint`` over all entries;
- file digest: SHA-256 of the file.

``verify`` checks both digests. The runner calls it before and after
every evaluation run (item 21). Stores are opened read-only.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from cnc_tending.memory.v3 import store

STORE = Path("docs/data/phase6c_store_population_1.sqlite")
STORE_VERSION = "strategy-store/1"
CONTENT_FINGERPRINT = "f1e01a1e2c7cf05635151e61947f5fb561fd465915cea0f96a4ba6583743bf9d"
FILE_SHA256 = "0c41a541ad0813822045e33d842a45c52a8c74c659f17c4be575c604d0c1d7b2"
ENTRIES = 450
PROVENANCE = {
    "built_from": "population-1 (experiments/strategy_population_6c.json), "
                  "150 episodes, 60 configurations, 6c-population seeds",
    "built_by": "memory.v3.store.build, frozen copy of commit 9126d88",
    "recorded_in": "docs/PHASE6C_PILOT.md (items 32-33)",
}


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(path: Path = STORE) -> dict[str, Any]:
    """Raise if the store differs from the frozen one; return its report."""
    sha = file_digest(path)
    report = store.report(path)
    problems = []
    if sha != FILE_SHA256:
        problems.append(f"file digest {sha}")
    if report.fingerprint != CONTENT_FINGERPRINT:
        problems.append(f"content fingerprint {report.fingerprint}")
    if report.entries != ENTRIES or report.version != STORE_VERSION:
        problems.append(f"{report.entries} entries, {report.version}")
    if report.by_partition != {"6c-population": ENTRIES}:
        problems.append(f"partitions {report.by_partition}")
    if problems:
        raise RuntimeError(f"{path} is not the frozen store: {'; '.join(problems)}")
    return {"path": str(path), "file_sha256": sha, "fingerprint": report.fingerprint,
            "entries": report.entries, "version": report.version,
            "by_partition": report.by_partition}
