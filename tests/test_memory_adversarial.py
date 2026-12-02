"""The robot stays safe when memory is wrong, stale, missing or misleading."""

from dataclasses import replace
from pathlib import Path

from memory_helpers import context
from test_memory_policy_integration import HIGH, UNSAFE
from test_memory_retrieval import REROUTE, stored

from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.configuration import MemoryConfig
from cnc_tending.memory.hybrid_policy import HybridMemoryPolicy
from cnc_tending.memory.policies import build_policy
from cnc_tending.memory.structured_policy import StructuredMemoryPolicy
from cnc_tending.recovery.context import HistoryEntry
from cnc_tending.recovery.reactive import ReactivePolicy, variant

REACTIVE = [variant(p) for p in ReactivePolicy().propose(context())]


def order(memory, ctx=None, policy=StructuredMemoryPolicy):  # type: ignore[no-untyped-def]
    return [variant(p) for p in policy(memory).propose(ctx or context())]


def test_unsafe_successes_do_not_count() -> None:
    # "verified" records whose after-state shows the part loose
    lying = [replace(e, after=replace(e.after, part_control="loose"))
             for e in (stored(HIGH, index=i) for i in range(3))]
    assert order(lying)[0] != variant(HIGH)


def test_outdated_parameters_and_versions_are_ignored(tmp_path: Path) -> None:
    assert order([stored(UNSAFE, index=i) for i in range(3)]) == REACTIVE
    path = tmp_path / "m.sqlite"
    store = ExternalMemoryAdapter.open("sqlite", path)
    for i in range(3):
        entry = stored(HIGH, index=i).to_entry()
        store.record(replace(entry, payload={**entry.payload,
                                             "schema_version": "cnc-experience/0"}))
    store.close()
    policy = build_policy(MemoryConfig(path=path))
    assert len(policy.index) == 0 and len(policy.notes) == 3
    assert [variant(p) for p in policy.propose(context())] == REACTIVE


def test_unavailable_storage_falls_back(tmp_path: Path) -> None:
    policy = build_policy(MemoryConfig(path=tmp_path / "gone.sqlite"))
    assert [variant(p) for p in policy.propose(context())] == REACTIVE


def test_misleading_and_conflicting_memories_do_not_decide() -> None:
    far = [stored(HIGH, index=i, part_position_m=(0.75, -0.1, 0.83),
                  tcp_position_m=(0.75, -0.1, 0.9)) for i in range(3)]
    assert order(far, policy=HybridMemoryPolicy) == REACTIVE
    conflicting = [stored(HIGH, verified=i % 2 == 0, index=i) for i in range(6)]
    assert order(conflicting) == REACTIVE


def test_repeated_ineffective_actions_are_not_offered_again() -> None:
    failed = HistoryEntry(HIGH.action, "align_with_fixture", False, "blocked",
                          variant(HIGH))
    ctx = replace(context(), history=(failed,))
    remembered = [stored(HIGH, index=i) for i in range(5)]   # memory insists
    proposals = order(remembered, ctx)
    assert variant(HIGH) not in proposals                    # repeat limit holds
    assert variant(REROUTE) in proposals
