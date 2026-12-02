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


def test_compare_before_and_after() -> None:
    from dataclasses import replace

    from memory_helpers import observation, safety

    from cnc_tending.memory.snapshot import after_action, compare
    from cnc_tending.recovery.safety import PartControl

    before = snapshot(context(obs=observation(part_yaw_rad=3.1)))
    obs = observation(part_position_m=(0.42, -0.1, 0.80), part_yaw_rad=-3.1,
                      part_supports=("input_tray",), finger_forces_n=(0.0, 0.0))
    after = after_action("align_with_fixture", obs,
                         safety(obs, part_control=PartControl.SUPPORTED))
    change = compare(before, after)
    assert abs(change.part_moved_m - 0.03) < 1e-9
    assert abs(change.part_turned_rad - (2 * 3.141592653589793 - 6.2)) < 1e-5  # wraps
    assert change.supports_gained == ("input_tray",)
    assert change.part_control == ("held", "supported")
    assert change.grip_force_change_n == -20.0
    assert after.symptoms == () and after.failure_reason == ""
    assert replace(after, stage="x").stage == "x"
