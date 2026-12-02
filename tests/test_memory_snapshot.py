"""Pre-recovery observation snapshots."""

import json

from failure_helpers import armed
from memory_helpers import context

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.snapshot import ObservationSnapshot, sanitise, snapshot
from cnc_tending.recovery.context import EpisodeHistory, build_context


def test_snapshot_round_trip_and_json() -> None:
    snap = snapshot(context())
    assert ObservationSnapshot.from_dict(json.loads(json.dumps(snap.to_dict()))) == snap
    assert snap.symptom_kinds == ("unexpected_contact",)
    assert snap.part_control == "held"


def test_injected_object_names_are_removed() -> None:
    snap = snapshot(context())
    text = json.dumps(snap.to_dict())
    assert "fault_" not in text and "unknown_object" in snap.failure_reason
    assert sanitise("touch fault_door_block and fault_debris") == (
        "touch unknown_object and unknown_object")


def test_snapshot_from_a_real_cell_has_no_labels() -> None:
    cell, injector, _ = armed(FailureId.F02, Severity.HIGH)
    ctx = build_context(cell, "acquire_workpiece", "grasp failed", (),
                        EpisodeHistory(), 8, 300.0)
    snap = snapshot(ctx)
    assert snap.part_shape == "billet"
    assert abs(snap.part_yaw_rad) > 0.5        # the injected yaw, as observed
    text = json.dumps(snap.to_dict())
    for label in ("F02", "severity", "inject", "high"):
        assert label not in text
    injector.finish()
