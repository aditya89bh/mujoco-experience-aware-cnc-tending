"""Phase 7 evaluation seeds (item 12).

The evaluation draws only from the range reserved for it since Phase 6
(5000-5999):

- Group A (normal variation): 5000-5499;
- Group B (injected failures): 5500-5999.

``audit`` checks that this range was never used for development,
memory population, retrieval calibration, controller tuning or an
earlier pilot:

- no other partition of any phase overlaps it;
- no experience in the evaluated memory store comes from it;
- no committed matrix or data file, and no local result file if present,
  names a seed in it (other than the Phase 7 matrices themselves).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

PHASE7 = range(5000, 6000)
GROUP_SEEDS = {"A": range(5000, 5500), "B": range(5500, 6000)}
# Preflight checks (item 54) run on Phase 6 development seeds, never on
# evaluation seeds.
PREFLIGHT_SEEDS = range(0, 100)
PHASE7_MATRICES = ("phase7_group_a.json", "phase7_group_b.json")


def _seeds(obj: Any) -> Iterator[int]:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in ("seed", "seeds") or key.endswith("_seed"):
                if isinstance(value, int) and not isinstance(value, bool):
                    yield value
                elif isinstance(value, list):
                    yield from (v for v in value if isinstance(v, int))
            yield from _seeds(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _seeds(value)


def _file_seeds(path: Path) -> Iterator[int]:
    if path.suffix == ".jsonl":
        for line in path.read_text().splitlines():
            if line.strip():
                yield from _seeds(json.loads(line))
    else:
        yield from _seeds(json.loads(path.read_text()))


def audit(root: Path = Path(".")) -> dict[str, Any]:
    from cnc_tending.evaluation import stores
    from cnc_tending.memory.v3 import store
    from cnc_tending.memory.v3.provenance import all_ranges

    overlaps = sorted(name for name, r in all_ranges().items()
                      if name != "evaluation" and set(r) & set(PHASE7))
    store_hits = sorted({e.seed for e in store.load(root / stores.STORE)
                         if e.seed in PHASE7})
    files = [p for p in (root / "experiments").rglob("*.json")
             if p.name not in PHASE7_MATRICES]
    data = root / "docs" / "data"
    files += [p for p in [*data.glob("*.json"), *data.glob("*.jsonl")]
              if not p.name.startswith("phase7")]   # Phase 7's own outputs
    results = root / "results"
    if results.exists():
        files += [p for p in results.rglob("*.jsonl")
                  if "phase7" not in p.parts and not p.name.startswith("phase7")]
    file_hits = {str(p): s for p in files for s in _file_seeds(p) if s in PHASE7}
    return {"overlapping_partitions": overlaps, "store_seeds": store_hits,
            "files_checked": len(files), "files_with_phase7_seeds": file_hits,
            "clean": not overlaps and not store_hits and not file_hits}
