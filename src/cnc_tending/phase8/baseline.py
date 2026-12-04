"""Item 01: verify the Phase 7 baseline before Phase 8 changes anything.

Checks, against the committed Phase 7 manifests:

- **controllers**: every package digest and every controller fingerprint
  equals the Phase 7 freeze manifest (``phase7_freeze_manifest.json``);
- **memory store**: the frozen 450-experience store is byte-identical
  (``evaluation.stores.verify``);
- **results**: the compressed Phase 7 records match their recorded
  SHA-256 digests (``phase7_results_manifest.json``), as do the related
  data files;
- **workpieces**: the three evaluated workpiece configurations are
  unchanged;
- **seed partitions**: every declared partition of every earlier phase is
  disjoint from the Phase 7 evaluation range.

``git`` (history and HEAD) is checked separately when a repository is
available (``history``); CI status is not visible from code and is
recorded in the Phase 8 log.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from cnc_tending.evaluation import fingerprints, stores
from cnc_tending.evaluation.controllers import CONTROLLERS
from cnc_tending.evaluation.seeds import PHASE7

FREEZE = Path("docs/data/phase7_freeze_manifest.json")
RESULTS = Path("docs/data/phase7_results_manifest.json")
PHASE7_HEAD = "944387a5dfb8f76b5741aa44f43e63680bab2442"
PHASE7_COMMITS = 377


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def controllers(root: Path = Path(".")) -> dict[str, Any]:
    frozen = json.loads((root / FREEZE).read_text())
    found = fingerprints.digests()
    packages = {p: found[p] == d for p, d in frozen["package_digests"].items()}
    prints = {n: fingerprints.controller_fingerprint(n, found)
              == frozen["controllers"][n]["fingerprint"] for n in CONTROLLERS}
    return {"packages": packages, "controllers": prints,
            "ok": all(packages.values()) and all(prints.values())
            and set(prints) == set(frozen["controllers"])}


def results(root: Path = Path(".")) -> dict[str, Any]:
    manifest = json.loads((root / RESULTS).read_text())
    files = {name: sha256(root / f["compressed"]) == f["compressed_sha256"]
             for name, f in manifest["files"].items()}
    related = {name: sha256(root / name) == digest
               for name, digest in manifest["related"].items()}
    return {"records": files, "related": related,
            "ok": all(files.values()) and all(related.values())}


def workpieces(root: Path = Path(".")) -> dict[str, Any]:
    frozen = json.loads((root / FREEZE).read_text())["workpiece_configurations_sha256"]
    found = {p: sha256(root / "experiments" / f"{p}.json") == d
             for p, d in frozen.items()}
    return {"parts": found, "ok": all(found.values())}


def partitions() -> dict[str, Any]:
    from cnc_tending.memory.v3.provenance import all_ranges

    ranges = all_ranges()
    clash = sorted(n for n, r in ranges.items()
                   if n != "evaluation" and set(r) & set(PHASE7))
    return {"partitions": {n: [r.start, r.stop] for n, r in sorted(ranges.items())},
            "overlapping_evaluation": clash, "ok": not clash}


def history(root: Path = Path(".")) -> dict[str, Any]:
    """The Phase 7 HEAD is an ancestor of the current HEAD (history kept)."""
    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=root, capture_output=True,
                              text=True, check=False)

    ancestor = git("merge-base", "--is-ancestor", PHASE7_HEAD, "HEAD").returncode == 0
    count = git("rev-list", "--count", PHASE7_HEAD)
    return {"phase7_head": PHASE7_HEAD, "phase7_head_is_ancestor": ancestor,
            "commits_to_phase7_head": int(count.stdout) if count.returncode == 0
            else None,
            "ok": ancestor and count.stdout.strip() == str(PHASE7_COMMITS)}


def verify(root: Path = Path("."), with_git: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {
        "controllers": controllers(root),
        "store": stores.verify(root / stores.STORE),
        "results": results(root), "workpieces": workpieces(root),
        "partitions": partitions()}
    if with_git:
        out["history"] = history(root)
    out["ok"] = all(v.get("ok", True) for v in out.values() if isinstance(v, dict))
    return out
