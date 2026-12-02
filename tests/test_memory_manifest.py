"""The committed memory dataset manifest is consistent with its matrix."""

import hashlib
import json
from pathlib import Path

from cnc_tending.memory.provenance import Partition, partition_of_seed

MANIFEST = Path("docs/data/memory_population_manifest.json")


def test_manifest_matches_the_declared_matrix() -> None:
    manifest = json.loads(MANIFEST.read_text())
    matrix = Path(manifest["matrix"]["path"])
    digest = hashlib.sha256(matrix.read_bytes()).hexdigest()
    assert digest == manifest["matrix"]["sha256"]
    assert all(partition_of_seed(s) is Partition.POPULATION
               for s in manifest["seed_partitions"]["population"])
    assert manifest["episodes"] == sum(manifest["episodes_by_controller"].values())
    assert manifest["experiences"] == sum(manifest["action_levels"].values())
    assert manifest["stored_entries"] == manifest["experiences"] + manifest["episodes"]
    index = Path("docs/data/memory_population_episodes.jsonl")
    episodes = index.read_text().splitlines()
    assert len(episodes) == manifest["episodes"]
    assert manifest["unreadable_records"] == manifest["recording_errors"] == 0
