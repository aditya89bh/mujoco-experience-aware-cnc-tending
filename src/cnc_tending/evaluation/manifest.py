"""The Phase 7 freeze manifest (item 08).

One JSON document names everything the evaluation depends on: the five
controllers (cell, selector, recovery, store), the frozen package digests
and controller fingerprints, the memory store, the workpiece
configurations, the implementation versions recorded in every
experience, and the recovery budget. ``docs/data/phase7_freeze_manifest.json``
is the committed copy. ``frozen_part`` must equal it at evaluation time
(``tests/test_phase7_manifest.py``). The launch manifest (item 55) adds
the commit and environment of the run itself.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any

MANIFEST = Path("docs/data/phase7_freeze_manifest.json")
MANIFEST_VERSION = "phase7-freeze/1"


def _workpieces(experiments: Path = Path("experiments")) -> dict[str, str]:
    return {p: hashlib.sha256((experiments / f"{p}.json").read_bytes()).hexdigest()
            for p in ("billet", "cylinder", "irregular")}


def frozen_part() -> dict[str, Any]:
    """Everything that must not change during the evaluation."""
    from cnc_tending.evaluation import stores
    from cnc_tending.evaluation.controllers import CONTROLLERS, PRIMARY
    from cnc_tending.evaluation.fingerprints import controller_fingerprint, digests
    from cnc_tending.memory.v3.retrieval import RETRIEVAL_VERSION
    from cnc_tending.memory.v3.selector import SELECTOR_VERSION
    from cnc_tending.recovery.budgets import RecoveryBudget
    from cnc_tending.strategy.cell import versions
    from cnc_tending.strategy.conventional import CONVENTIONAL_VERSION
    from cnc_tending.strategy.tuned import TUNED_VERSION

    found = digests()
    return {
        "manifest_version": MANIFEST_VERSION,
        "controllers": {
            n: {**asdict(c), "fingerprint": controller_fingerprint(n, found)}
            for n, c in CONTROLLERS.items()},
        "primary_comparison": list(PRIMARY),
        "package_digests": found,
        "store": stores.verify(),
        "store_provenance": stores.PROVENANCE,
        "workpiece_configurations_sha256": _workpieces(),
        "implementation_versions": {
            **versions(), "conventional": CONVENTIONAL_VERSION, "tuned": TUNED_VERSION,
            "memory_selector": SELECTOR_VERSION, "retrieval": RETRIEVAL_VERSION,
            "store": stores.STORE_VERSION},
        "recovery_budget": asdict(RecoveryBudget()),
    }


def environment() -> dict[str, str]:
    import mujoco
    import numpy

    def git(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], capture_output=True, text=True,
                                  check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return "unknown"

    return {"commit": git("rev-parse", "HEAD"),
            "dirty": str(bool(git("status", "--porcelain"))),
            "python": platform.python_version(), "mujoco": mujoco.__version__,
            "numpy": numpy.__version__, "platform": platform.platform()}


def write(path: Path = MANIFEST) -> dict[str, Any]:
    data = frozen_part()
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    return data


def check(path: Path = MANIFEST) -> None:
    recorded = json.loads(path.read_text())
    current = json.loads(json.dumps(frozen_part(), sort_keys=True))
    if recorded != current:
        changed = sorted(k for k in set(recorded) | set(current)
                         if recorded.get(k) != current.get(k))
        raise RuntimeError(f"system differs from the freeze manifest: {changed}")
