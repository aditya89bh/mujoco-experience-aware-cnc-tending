"""Item 58: completeness and equivalent conditions (synthetic records, and
the committed result of the final records)."""

import json
from pathlib import Path
from typing import Any

from cnc_tending.evaluation.conditions import conditions
from cnc_tending.evaluation.controllers import CONTROLLERS


def _record(controller: str, configuration: str = "B000|billet|5500|F01-low",
            activated: float | None = 1.0, start: float = 0.0) -> dict[str, Any]:
    return {"key": f"r|{configuration}|{controller}", "configuration": configuration,
            "controller": controller, "group": "B", "failure_id": "F01",
            "initial_state": {"x": start},
            "injection": {"injections": [{
                "failure_id": "F01", "severity": "low", "parameters": {},
                "trigger": {"kind": "stage_entry"}, "activation_time_s": activated,
                "status": "completed" if activated is not None else "not_triggered"}]}}


def test_problems_are_reported() -> None:
    records = [_record("tuned-v3"), _record("memory-hybrid-v3", activated=None,
                                            start=1.0), _record("tuned-v3")]
    found = conditions(records, ["tuned-v3", "memory-hybrid-v3", "fixed"])
    assert found["repeated"] == ["r|B000|billet|5500|F01-low|tuned-v3"]
    assert found["incomplete_configurations"] == ["B000|billet|5500|F01-low"]
    assert found["initial_state_differs"] == ["B000|billet|5500|F01-low"]
    assert found["failure_activation_differs"] == ["B000|billet|5500|F01-low"]
    assert found["pair_exposure"]["memory-hybrid-v3 vs tuned-v3"] == {"only_b": 1}


def test_final_records_were_complete_and_equivalent() -> None:
    found = json.loads(Path("docs/data/phase7_conditions.json").read_text())
    assert found["episodes"] == 1500 and found["configurations"] == 300
    assert found["per_controller"] == {name: 300 for name in sorted(CONTROLLERS)}
    for problem in ("repeated", "incomplete_configurations", "initial_state_differs",
                    "failure_plan_differs"):
        assert found[problem] == []
