"""Item 55: the launch manifest of the final evaluation.

Written before the first evaluation episode. It records the exact code
the evaluation runs (a commit, run from a frozen copy of that commit so
later work on the repository cannot reach the running workers), the
environment, the declared configurations, the controller and store
fingerprints, and the frozen protocol. ``check`` re-derives everything
but the environment and compares.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from cnc_tending.evaluation import manifest, runner, schema, stores
from cnc_tending.evaluation.controllers import CONTROLLERS
from cnc_tending.evaluation.fingerprints import controller_fingerprint, digests
from cnc_tending.evaluation.matrix import MATRIX_VERSION, load

LAUNCH = Path("docs/data/phase7_launch_manifest.json")
MATRICES = (Path("experiments/phase7_group_a.json"),
            Path("experiments/phase7_group_b.json"))
OUTPUTS = {"phase7-a": "results/phase7/group_a.jsonl",
           "phase7-b": "results/phase7/group_b.jsonl"}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def declared() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for path in MATRICES:
        matrix, configs, episodes = load(path)
        keys = "\n".join(e.key for e in episodes).encode()
        out[matrix["run"]] = {
            "matrix": str(path), "matrix_sha256": _sha(path),
            "configurations": len(configs), "episodes": len(episodes),
            "episode_keys_sha256": hashlib.sha256(keys).hexdigest(),
            "seeds": [min(c.seed for c in configs), max(c.seed for c in configs)],
            "output": OUTPUTS[matrix["run"]]}
    return out


def frozen() -> dict[str, Any]:
    found = digests()
    return {
        "versions": {"matrix": MATRIX_VERSION, "runner": runner.RUNNER_VERSION,
                     "schema": schema.SCHEMA_VERSION},
        "controllers": {n: controller_fingerprint(n, found) for n in CONTROLLERS},
        "package_digests": found,
        "store": {"path": str(stores.STORE), "file_sha256": stores.FILE_SHA256,
                  "fingerprint": stores.CONTENT_FINGERPRINT,
                  "entries": stores.ENTRIES},
        "protocol_sha256": _sha(Path("docs/PHASE7_PROTOCOL.md")),
        "freeze_manifest_sha256": _sha(manifest.MANIFEST),
        "declared": declared(),
        "execution": {"order": ["phase7-a", "phase7-b"], "workers": 4,
                      "command": "cnc-phase7 run <matrix> --out <output> --workers 4",
                      "infrastructure_retries": 2}}


def write(code_commit: str, path: Path = LAUNCH) -> dict[str, Any]:
    stores.verify()
    data = {"version": "phase7-launch/1", "code_commit": code_commit,
            "environment": manifest.environment(), **frozen()}
    path.write_text(json.dumps(data, indent=1) + "\n")
    return data


def check(path: Path = LAUNCH) -> list[str]:
    """Differences between the recorded launch and the code as it is now."""
    recorded = json.loads(path.read_text())
    now = frozen()
    return [key for key in now if recorded.get(key) != json.loads(json.dumps(now[key]))]
