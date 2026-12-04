"""Item 39: the Phase 8 execution code, frozen before the final runs.

``EXECUTION`` lists every Phase 8 module that decides what happens in an
episode: what is simulated, observed, injected, worn, laid out, chosen,
stored or recorded. ``manifest`` fingerprints them (SHA-256 of the
source), together with every declared final matrix and the frozen Phase 7
fingerprints of ``phase8.baseline``; ``docs/data/phase8_freeze_manifest.json``
holds the frozen state and ``tests/test_phase8_freeze.py`` fails if any
of it changes. Analysis, reporting and documentation modules are not
frozen: they read records and change no episode.

A store built after the freeze (the expanded, variant and target stores,
built from completed collections by fixed code) is added to the manifest
with its digest when it is built, before any final run reads it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

MANIFEST = Path("docs/data/phase8_freeze_manifest.json")
EXECUTION = ("adaptive", "controllers", "degradation", "failures", "matrix",
             "observation", "partitions", "population", "rules", "runner",
             "sequences", "stores", "workcell")
SOURCE = Path("src/cnc_tending/phase8")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(root: Path = Path(".")) -> dict[str, Any]:
    from cnc_tending.phase8 import protocols

    return {"modules": {m: _sha(root / SOURCE / f"{m}.py") for m in EXECUTION},
            "matrices": {k: v["sha256"] for k, v in
                         sorted(protocols.declared(root).items())}}


def stores(root: Path = Path(".")) -> dict[str, str]:
    found = {}
    for name in ("phase8_store_expanded.sqlite", "phase8_store_variants.json",
                 "phase8_store_target.sqlite"):
        path = root / "docs/data" / name
        if path.exists():
            found[name] = _sha(path)
    return found


def check(root: Path = Path(".")) -> list[str]:
    """Every difference between the code and the frozen manifest."""
    frozen = json.loads((root / MANIFEST).read_text())
    now = manifest(root)
    out = [f"module {m} changed" for m, h in frozen["modules"].items()
           if now["modules"].get(m) != h]
    out += [f"matrix {m} changed or missing" for m, h in frozen["matrices"].items()
            if now["matrices"].get(m) != h]
    current = stores(root)
    out += [f"store {s} changed or missing" for s, h in frozen.get("stores", {}).items()
            if current.get(s) != h]
    return out
