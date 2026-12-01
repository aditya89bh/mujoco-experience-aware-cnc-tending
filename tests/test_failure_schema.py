"""Failure trigger and observation schemas."""

import pytest

from cnc_tending.failures.schema import Event, Trigger, TriggerKind
from cnc_tending.tending.cycle import Stage


def test_trigger_constructors_and_round_trip() -> None:
    for trigger in (Trigger.at_stage("clamp", 0.5), Trigger.at_time(12.0),
                    Trigger.on_event(Event.TRANSPORTING, 1.0)):
        assert Trigger.from_dict(trigger.to_dict()) == trigger
    assert Trigger.at_stage(Stage.MACHINING).stage is Stage.MACHINING


@pytest.mark.parametrize("stage", list(Stage))
def test_every_cycle_stage_is_a_valid_trigger_stage(stage: Stage) -> None:
    assert Trigger.at_stage(stage.value).kind is TriggerKind.STAGE_ENTRY


@pytest.mark.parametrize("raw, message", [
    ({"kind": "stage_entry", "stage": "lunch"}, "lunch"),
    ({"kind": "stage_entry"}, "needs exactly 'stage'"),
    ({"kind": "sim_time", "time_s": -1.0}, "non-negative"),
    ({"kind": "event", "event": "teleport"}, "teleport"),
    ({"kind": "event", "event": "door_moving", "stage": "clamp"}, "needs exactly"),
    ({"kind": "stage_entry", "stage": "clamp", "delay_s": 1e4}, "delay"),
    ({"kind": "stage_entry", "stage": "clamp", "when": 3}, "unknown trigger fields"),
    ({"kind": "whenever", "stage": "clamp"}, "whenever"),
])
def test_invalid_triggers_are_rejected(raw: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Trigger.from_dict(raw)


def test_symptoms_round_trip_and_validate() -> None:
    from cnc_tending.failures.symptoms import Symptom, SymptomKind

    symptom = Symptom(SymptomKind.IN_HAND_SLIP, 12.5, "transport_to_machine",
                      "part slipped 6.1 mm in the grasp", {"slip_m": 0.0061})
    assert Symptom.from_dict(symptom.to_dict()) == symptom
    with pytest.raises(ValueError):
        Symptom(SymptomKind.TIMEOUT, -1.0, "clamp", "late")
    with pytest.raises(ValueError):
        Symptom(SymptomKind.TIMEOUT, 1.0, "clamp", "late", {"x": float("inf")})
    with pytest.raises(ValueError, match="unknown symptom fields"):
        Symptom.from_dict({**symptom.to_dict(), "scenario": "F06"})


def test_symptom_schema_cannot_carry_injection_identity() -> None:
    from dataclasses import fields

    from cnc_tending.failures.symptoms import Symptom, SymptomKind
    from cnc_tending.failures.taxonomy import FailureId

    assert {f.name for f in fields(Symptom)} == {
        "kind", "time_s", "source", "message", "measurements"}
    assert not {k.value for k in SymptomKind} & {f.value for f in FailureId}
