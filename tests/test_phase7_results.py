"""Item 60: the frozen evaluation records match their manifest, follow
the schema and hold every declared episode exactly once."""

import gzip
import hashlib
import json
from pathlib import Path

import pytest

from cnc_tending.evaluation.matrix import load
from cnc_tending.evaluation.schema import validate

MANIFEST = json.loads(Path("docs/data/phase7_results_manifest.json").read_text())


@pytest.mark.parametrize("name", sorted(MANIFEST["files"]))
def test_frozen_records(name: str) -> None:
    entry = MANIFEST["files"][name]
    packed = Path(entry["compressed"]).read_bytes()
    assert hashlib.sha256(packed).hexdigest() == entry["compressed_sha256"]
    raw = gzip.decompress(packed)
    assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
    matrix = Path(entry["matrix"])
    assert hashlib.sha256(matrix.read_bytes()).hexdigest() == entry["matrix_sha256"]
    records = [json.loads(line) for line in raw.decode().splitlines()]
    assert len(records) == entry["records"]
    _, _, episodes = load(matrix)
    assert sorted(r["key"] for r in records) == sorted(e.key for e in episodes)
    assert all(validate(r) == [] for r in records)
    launch = json.loads(Path("docs/data/phase7_launch_manifest.json").read_text())
    assert all(r["controller_fingerprint"] == launch["controllers"][r["controller"]]
               for r in records)


def test_related_records_are_unchanged() -> None:
    for path, digest in MANIFEST["related"].items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
