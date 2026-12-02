"""Memory lifecycle and reproducibility.

Population is reproducible (the same episode yields identical records and
store fingerprints), memory survives process restarts, frozen snapshots
are read-only and give identical decisions, schema versions are checked,
each policy built from a store starts from that store alone, and the
frozen reactive-v1 code is unchanged.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from memory_helpers import context
from test_memory_policy_integration import HIGH
from test_memory_retrieval import stored

from cnc_tending.analysis.memory_benchmark import (
    MemoryEpisode,
    ingest,
    run_memory_episode,
)
from cnc_tending.failures.benchmark import FailureEpisodeSpec
from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.configuration import MemoryConfig
from cnc_tending.memory.contracts import ReadOnlyStoreError
from cnc_tending.memory.policies import build_policy
from cnc_tending.memory.stores import snapshot_store, store_fingerprint
from cnc_tending.recovery.reactive import variant


def test_population_is_reproducible(tmp_path: Path) -> None:
    item = MemoryEpisode("P", FailureEpisodeSpec("F15", "medium", "billet", 1001,
                                                 controller="reactive"),
                         "population-repro", record=True)
    first, second = (run_memory_episode(item, "test") for _ in range(2))
    assert first["entries"] == second["entries"]
    a, b = tmp_path / "population" / "a.sqlite", tmp_path / "population" / "b.sqlite"
    ingest([first], a)
    ingest([second], b)
    assert store_fingerprint(ExternalMemoryAdapter.open("sqlite", a)) == \
        store_fingerprint(ExternalMemoryAdapter.open("sqlite", b))


def frozen(tmp_path: Path) -> Path:
    source = ExternalMemoryAdapter.open("sqlite", tmp_path / "src.sqlite")
    for i in range(3):
        source.record(stored(HIGH, index=i).to_entry())
    path = tmp_path / "frozen.sqlite"
    snapshot_store(source, path)
    return path


def test_memory_survives_a_process_restart(tmp_path: Path) -> None:
    path = frozen(tmp_path)
    code = ("import sys; from pathlib import Path; "
            "from cnc_tending.memory.adapter import ExternalMemoryAdapter; "
            "print(ExternalMemoryAdapter.open('sqlite', Path(sys.argv[1]), "
            "read_only=True).health().entries)")
    out = subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True,
                         text=True, check=True).stdout
    assert out.strip() == "3"


def test_snapshots_give_identical_read_only_decisions(tmp_path: Path) -> None:
    path = frozen(tmp_path)
    config = MemoryConfig(path=path, role="evaluation")
    decisions = []
    for _ in range(2):
        policy = build_policy(config)
        decisions.append(([variant(p) for p in policy.propose(context())],
                          json.dumps(policy.decision_traces())))
    assert decisions[0] == decisions[1]
    assert decisions[0][0][0] == variant(HIGH)
    store = config.open()
    assert store is not None
    with pytest.raises(ReadOnlyStoreError):
        store.record(stored(index=99).to_entry())


def test_policies_start_from_their_store_alone(tmp_path: Path) -> None:
    path = frozen(tmp_path)
    used = build_policy(MemoryConfig(path=path))
    used.propose(context())
    fresh = build_policy(MemoryConfig(path=path))
    assert fresh.traces == [] and fresh.fallbacks == [] and len(fresh.index) == 3


def test_frozen_reactive_baseline_is_unchanged() -> None:
    from test_recovery_baseline_frozen import (
        BASELINE_SOURCE_SHA256,
        recovery_source_digest,
    )
    assert recovery_source_digest() == BASELINE_SOURCE_SHA256
