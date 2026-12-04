"""Item 18: which recovery actions lack historical evidence.

Combines the frozen store's coverage (``memory.v3.coverage``: independent
configurations per choice point, shape and option) with what the Phase 7
evaluation offered: every option that was valid at a choice point of a
``memory-hybrid-v3`` episode, and how often memory then abstained for
lack of evidence. An option is *covered* when the store holds evidence
from at least ``MIN_CONFIGURATIONS`` (3) independent configurations for
that choice point and shape, the selectors' own threshold. The store holds
no episode with an injected failure, so failure recovery has no evidence
at all.
"""

from __future__ import annotations

import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from cnc_tending.memory.v3 import coverage, store
from cnc_tending.memory.v3.selector import MIN_CONFIGURATIONS

STORE = Path("docs/data/phase6c_store_population_1.sqlite")
RECORDS = (Path("docs/data/phase7_records/group_a.jsonl.gz"),
           Path("docs/data/phase7_records/group_b.jsonl.gz"))


def phase7_offers(memory: str = "memory-hybrid-v3") -> dict[str, Any]:
    offered: Counter[str] = Counter()
    reasons: dict[str, Counter[str]] = defaultdict(Counter)
    for path in RECORDS:
        with gzip.open(path, "rt") as stream:
            for line in stream:
                r = json.loads(line)
                if r["controller"] != memory:
                    continue
                for d in r.get("decisions", []):
                    for option in d["valid"]:
                        offered[f"{d['choice']}|{r['part']}|{option}"] += 1
                for e in r.get("memory", []):
                    reasons[e["choice"]][e["reason"].split(":")[0]] += 1
    return {"offered": dict(sorted(offered.items())),
            "reasons": {k: dict(v) for k, v in sorted(reasons.items())}}


def report(path: Path = STORE) -> dict[str, Any]:
    cells = coverage.cells(store.load(path))
    offers = phase7_offers()
    shape = {"billet": "billet", "cylinder": "cylinder", "irregular": "irregular"}
    gaps = []
    for key, times in offers["offered"].items():
        choice, part, option = key.split("|")
        found = cells.get(f"{choice}|{shape[part]}|{option}", {})
        configs = int(found.get("configurations", 0))
        if configs < MIN_CONFIGURATIONS:
            gaps.append({"cell": key, "offered_in_phase7": times,
                         "configurations_in_store": configs})
    by_choice = Counter(g["cell"].split("|")[0] for g in gaps)
    return {"store_cells": cells, "phase7_offered": offers["offered"],
            "phase7_memory_reasons": offers["reasons"],
            "uncovered_offered_options": gaps,
            "uncovered_by_choice": dict(by_choice),
            "failure_episodes_in_store": 0,
            "min_configurations": MIN_CONFIGURATIONS}
