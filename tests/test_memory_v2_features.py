"""Stage-dependent feature relevance (features/2)."""

from memory_helpers import context, observation

from cnc_tending.memory.features import extract
from cnc_tending.memory.snapshot import snapshot
from cnc_tending.memory.v2.features import RELEVANT, extract_v2, group, relevant


def test_seating_error_only_where_seating_matters() -> None:
    assert not relevant("fixture.seating_error_m", "acquire_workpiece")
    assert not relevant("fixture.seating_error_m", "transport_to_machine")
    assert relevant("fixture.seating_error_m", "seat_workpiece")
    assert relevant("machine.door_position_m", "prepare_machine")
    assert group("clamp") == "fixture" and group("machining") == "machine"


def test_v2_is_a_selection_of_v1() -> None:
    grasp = snapshot(context("acquire_workpiece", obs=observation()))
    v1, v2 = extract(grasp), extract_v2(grasp)
    assert set(v2.values) < set(v1.values)
    assert all(v2.values[n] == v1.values[n] for n in v2.values)
    assert "part.x_m" not in v2.values and "robot.q0_rad" not in v2.values
    assert "grasp.stability" in v2.values
    every = {n for prefixes in RELEVANT.values() for n in v1.values
             if n.startswith(prefixes)}
    assert "fixture.seating_error_m" in every
