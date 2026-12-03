"""Item 20: failure-trigger consistency (synthetic records)."""

from typing import Any

from cnc_tending.evaluation.exposure import consistency, exposure, pair_exposure


def _record(controller: str, activated: float | None, trigger: str = "stage_entry",
            configuration: str = "B000|billet|5500|F01-low") -> dict[str, Any]:
    return {"configuration": configuration, "controller": controller,
            "failure_id": "F01",
            "injection": {"injections": [{
                "failure_id": "F01", "severity": "low", "parameters": {"x": 1.0},
                "trigger": {"kind": trigger}, "activation_time_s": activated,
                "status": "completed" if activated is not None else "not_triggered"}]}}


def test_activation_differences_are_recorded() -> None:
    found = consistency([_record("tuned-v3", 12.0), _record("memory-hybrid-v3", 14.5),
                         _record("fixed", None)])
    assert found["plans_differ"] == []
    assert found["activation_differs"] == ["B000|billet|5500|F01-low"]
    row = found["rows"][0]
    assert row["not_activated"] == ["fixed"] and row["activation_spread_s"] == 2.5


def test_a_different_plan_is_flagged() -> None:
    found = consistency([_record("tuned-v3", 1.0),
                         _record("memory-hybrid-v3", 1.0, trigger="sim_time")])
    assert found["plans_differ"] == ["B000|billet|5500|F01-low"]


def test_pair_exposure() -> None:
    a, b = _record("a", 1.0), _record("b", None)
    assert pair_exposure(a, b) == "only_a" and pair_exposure(b, a) == "only_b"
    assert pair_exposure(a, a) == "both" and pair_exposure(b, b) == "neither"
    assert exposure({"injection": {"injections": []}})["status"] == "none"
