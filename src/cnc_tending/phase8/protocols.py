"""Committed Phase 8 protocols: each final matrix's SHA-256 digest is
recorded in ``docs/data/phase8_protocols.json`` in the commit that declares
it, before it runs. ``check`` confirms that a matrix about to be run or
analysed is the declared one."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

RECORD = Path("docs/data/phase8_protocols.json")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def declared(root: Path = Path(".")) -> dict[str, Any]:
    path = root / RECORD
    return json.loads(path.read_text()) if path.exists() else {}


def check(matrix: Path, root: Path = Path(".")) -> None:
    found = declared(root).get(str(matrix))
    if found is None:
        raise ValueError(f"{matrix} has no committed protocol")
    if found["sha256"] != digest(root / matrix):
        raise ValueError(f"{matrix} differs from its committed protocol")
