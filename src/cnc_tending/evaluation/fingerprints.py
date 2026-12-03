"""Source fingerprints of everything the Phase 7 controllers run (item 03).

Each package is digested: SHA-256 over the relative path and contents
(line endings normalised) of every file in the package and its
sub-packages, in sorted path order. This includes modules, ``__init__.py``
files and, for ``models``, the MJCF and mesh assets. Any change to the
system under evaluation changes a digest
and fails ``tests/test_phase7_frozen.py``.

Controller-specific code:

- ``strategy``: the strategy cell, options, validation, variations,
  conventional and tuned selectors (``tuned-v3``, ``reactive-v3``);
- ``memory.v3``: experience, retrieval, comparison, selector and store
  (the three memory controllers).

Shared physical dependencies, the same for every controller:
``recovery`` (``reactive-v2`` included), ``tending`` (cycle and cell),
``manipulation``, ``machine``, ``robot``, ``environment``, ``fixtures``,
``models`` and ``failures`` (injection and evaluation).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import cnc_tending

PACKAGES = ("strategy", "memory/v3", "recovery", "tending", "manipulation",
            "machine", "robot", "environment", "fixtures", "models", "failures")

CONTROLLER_PACKAGES: dict[str, tuple[str, ...]] = {
    "fixed": ("tending",),
    "tuned-v3": ("strategy",),
    "memory-structured-v3": ("strategy", "memory/v3"),
    "memory-hybrid-v3": ("strategy", "memory/v3"),
    "memory-disabled-v3": ("strategy", "memory/v3"),
}
SHARED_PACKAGES = ("recovery", "tending", "manipulation", "machine", "robot",
                   "environment", "fixtures", "models", "failures")

ROOT = Path(cnc_tending.__file__).parent


def package_digest(package: str) -> str:
    root = ROOT / package
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def digests() -> dict[str, str]:
    return {p: package_digest(p) for p in PACKAGES}


def controller_fingerprint(name: str, found: dict[str, str] | None = None) -> str:
    """One digest per controller over its own and the shared packages."""
    found = found or digests()
    digest = hashlib.sha256()
    for package in (*CONTROLLER_PACKAGES[name], *SHARED_PACKAGES):
        digest.update(f"{package}={found[package]}\n".encode())
    return digest.hexdigest()
