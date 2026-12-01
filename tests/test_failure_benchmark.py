"""Failure benchmark runner, matrix expansion and metrics."""

import json
from pathlib import Path
from typing import Any

from cnc_tending.failures.benchmark import (
    FailureEpisodeSpec,
    load_matrix,
    matrix_specs,
    run_episode,
    summarise,
    write_results,
)
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId


def test_matrix_expands_scenarios_severities_parts_seeds_and_controls() -> None:
    specs = matrix_specs({"scenarios": ["F05", "F14"], "severities": ["low", "high"],
                          "parts": ["billet"], "seeds": [1, 2, 3],
                          "control_seeds": [7], "options": {
                              "F14": {"target": "hand"}}})
    assert len(specs) == 2 * 2 * 3 + 1
    assert specs[-1].nominal and specs[-1].seed == 7
    assert all(s.options == (("target", "hand"),) for s in specs
               if s.failure_id == "F14")
    assert {s.failure_id for s in specs if not s.nominal} == {"F05", "F14"}


def test_an_episode_record_is_complete_and_json_ready(tmp_path: Path) -> None:
    spec = FailureEpisodeSpec("F15", "medium", "billet", 0)
    record = run_episode(spec)
    json.dumps(record)
    assert record["spec"]["failure_id"] == "F15" and not record["success"]
    assert record["failed_stage"] == "prepare_machine"
    assert record["evaluation"]["verdict"] == "detected"
    assert record["wall_time_s"] > 0


def test_matrix_file_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "matrix.json"
    path.write_text(json.dumps({"scenarios": ["F01"], "severities": ["low"],
                                "parts": ["billet"], "seeds": [5],
                                "control_seeds": []}))
    matrix, specs = load_matrix(path)
    assert matrix["seeds"] == [5]
    assert specs == [FailureEpisodeSpec("F01", "low", "billet", 5)]


def test_the_declared_matrix_covers_every_scenario_severity_and_seed() -> None:
    matrix, specs = load_matrix(Path("experiments/benchmark_failures.json"))
    injected = [s for s in specs if not s.nominal]
    assert len(injected) == 16 * 3 * 3 >= 144
    assert sum(s.nominal for s in specs) == 6
    assert {s.failure_id for s in injected} == {f"F{i:02d}" for i in range(1, 17)}
    # Evaluation seeds are disjoint from the development seed.
    assert 0 not in {s.seed for s in specs}
    for spec in injected:  # every entry is a valid scenario configuration
        assert spec.part == "billet" and spec.machining_s == 5.0
        plan(FailureScenarioConfig(FailureId(spec.failure_id),
                                   Severity(spec.severity),
                                   options=dict(spec.options)), spec.part)


def _record(failure: str, severity: str, verdict: str, *, success: bool,
            latency: float | None = None, first: str | None = None,
            alarms: int = 0, safe: bool = True, activated: bool = True,
            stage: str = "") -> dict[str, Any]:
    spec = {"failure_id": failure, "severity": severity, "part": "billet",
            "seed": 1}
    evaluation = None if not failure else {
        "verdict": verdict, "false_alarms": alarms, "safe_termination": safe,
        "detection_latency_s": latency,
        "injection": {"activation_time_s": 1.0 if activated else None},
        "detection": {"first_kind": first,
                      "symptoms": [{"kind": first}] if first else []}}
    return {"spec": spec, "success": success, "failed_stage": stage,
            "wall_time_s": 2.0, "evaluation": evaluation}


def test_summary_counts_verdicts_latency_alarms_and_controls() -> None:
    records = [
        _record("F05", "high", "detected", success=False, latency=0.5,
                first="part_pushed", stage="acquire_workpiece"),
        _record("F05", "high", "detected", success=False, latency=1.5,
                first="part_pushed", stage="acquire_workpiece"),
        _record("F05", "low", "tolerated", success=True),
        _record("F07", "low", "tolerated", success=True, first="support_missing"),
        _record("F06", "high", "missed", success=False, alarms=1, safe=False,
                stage="transport_to_machine"),
        _record("F15", "low", "not_triggered", success=True, activated=False),
        _record("", "", "", success=True), _record("", "", "", success=False),
    ]
    summary = summarise(records)
    assert summary["episodes"] == 8 and summary["injected"] == 6
    assert summary["activated"] == 5
    assert summary["verdicts"] == {"detected": 2, "tolerated": 2, "missed": 1,
                                   "not_triggered": 1}
    assert summary["tolerated_with_symptoms"] == 1
    assert summary["detection_rate_of_harmful"] == 2 / 3
    assert summary["detection_latency_s"]["mean"] == 1.0
    assert summary["false_alarms"] == 1 and summary["unsafe_terminations"] == 1
    assert summary["nominal_controls"] == {"episodes": 2, "succeeded": 1}
    cell = summary["by_scenario_severity"]["F05/high"]
    assert cell["verdicts"] == {"detected": 2}
    assert cell["first_symptoms"] == {"part_pushed": 2}
    assert cell["failed_stages"] == {"acquire_workpiece": 2}
    assert cell["detection_latency_s"]["max"] == 1.5
    json.dumps(summary)


def test_write_results_records_every_episode(tmp_path: Path) -> None:
    records = [_record("F05", "low", "tolerated", success=True)]
    summary = write_results(tmp_path / "out.json", {"name": "t"}, records)
    saved = json.loads((tmp_path / "out.json").read_text())
    assert saved["summary"] == json.loads(json.dumps(summary))
    assert saved["episodes"] == records and saved["matrix"] == {"name": "t"}
