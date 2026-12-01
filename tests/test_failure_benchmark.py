"""Failure benchmark runner, matrix expansion and metrics."""

import json
from pathlib import Path

from cnc_tending.failures.benchmark import (
    FailureEpisodeSpec,
    load_matrix,
    matrix_specs,
    run_episode,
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
