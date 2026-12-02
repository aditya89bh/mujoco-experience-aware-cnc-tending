"""Experience validation and serialization round trips."""

import json
from dataclasses import replace

import pytest
from memory_helpers import context, observation, safety

from cnc_tending.memory.action import represent
from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.contracts import MemoryEntry
from cnc_tending.memory.experience import EpisodeRecord, RecoveryExperience, SchemaError
from cnc_tending.memory.identity import ExperienceIdentity
from cnc_tending.memory.outcome import (
    ActionLevel,
    ActionOutcome,
    EpisodeOutcome,
    rejected,
)
from cnc_tending.memory.snapshot import after_action, snapshot
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.policy import Proposal


def experience(level: ActionLevel = ActionLevel.VERIFIED) -> RecoveryExperience:
    before = snapshot(context())
    obs = observation(part_position_m=(0.42, -0.1, 0.9))
    identity = ExperienceIdentity.create("ep-test", 0, "reactive-v1", "cfg", 12.0)
    action = represent(Proposal(A.REPLAN, "raise", {"mode": "reroute",
                                                    "raise_m": 0.05}))
    if level is ActionLevel.REJECTED:
        return RecoveryExperience(identity, before, action, rejected(("budget",)))
    outcome = ActionOutcome(level, level is ActionLevel.VERIFIED,
                            "seat_workpiece" if level is ActionLevel.VERIFIED else "",
                            "ok", 7.4)
    return RecoveryExperience(identity, before, action, outcome,
                              after_action("align_with_fixture", obs, safety(obs)),
                              {"partition": "development"})


@pytest.mark.parametrize("level", list(ActionLevel))
def test_round_trip_through_json_and_store(level: ActionLevel) -> None:
    original = experience(level)
    entry = original.to_entry()
    assert entry.success is (level is ActionLevel.VERIFIED)
    wire = MemoryEntry(**{**entry.__dict__,
                          "payload": json.loads(json.dumps(entry.payload))})
    assert RecoveryExperience.from_entry(wire) == original
    store = ExternalMemoryAdapter.open("memory")
    store.record(entry)
    stored = store.lookup(entry.entry_id)
    assert stored is not None and RecoveryExperience.from_entry(stored) == original


def test_episode_record_round_trip() -> None:
    record = EpisodeRecord(EpisodeOutcome.from_terminal("ep-test", "safe_stop", 2, 40.0,
                                                        "part_lost"))
    assert EpisodeRecord.from_entry(record.to_entry()) == record
    assert not record.to_entry().success


def test_version_and_missing_fields_rejected() -> None:
    entry = experience().to_entry()
    for payload in ({**entry.payload, "schema_version": "cnc-experience/0"},
                    {k: v for k, v in entry.payload.items() if k != "action"},
                    {**entry.payload, "outcome": {"level": "teleported"}}):
        with pytest.raises(SchemaError):
            RecoveryExperience.from_entry(replace(entry, payload=payload))
    with pytest.raises(SchemaError):
        RecoveryExperience.from_entry(replace(entry, entry_id="exp-forged"))
    with pytest.raises(SchemaError):
        EpisodeRecord.from_entry(entry)


def test_executed_actions_need_an_after_snapshot() -> None:
    original = experience()
    with pytest.raises(SchemaError):
        replace(original, after=None)


def test_episode_outcome_is_linked_not_merged() -> None:
    from cnc_tending.memory.experience import link
    from cnc_tending.memory.recording import EpisodeRecorder

    recorder = EpisodeRecorder("ep-test", "reactive-v1", "cfg")
    attempt = experience()
    recorder.experiences.append(attempt)
    record = recorder.finish("completed", 131.0)
    assert record.outcome.recovery_attempts == 1
    with pytest.raises(RuntimeError):
        recorder.finish("unsafe_stop", 1.0)
    views = link([attempt.to_entry(), record.to_entry()])
    view = views["ep-test"]
    assert view.attempts == (attempt,)                  # unchanged action result
    assert view.outcome is not None and view.outcome.terminal_category == "completed"
