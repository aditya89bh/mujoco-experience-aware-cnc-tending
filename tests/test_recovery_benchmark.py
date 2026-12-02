"""The pre-declared paired recovery benchmark."""

from collections import Counter
from pathlib import Path

from cnc_tending.analysis.recovery_benchmark import (
    load_records,
    load_recovery_matrix,
    pair,
    run_paired,
)
from cnc_tending.failures.benchmark import FailureEpisodeSpec
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId


def test_the_declared_matrix_pairs_both_controllers_on_every_condition() -> None:
    matrix, specs = load_recovery_matrix(Path("experiments/benchmark_recovery.json"))
    assert len(specs) == 2 * (150 + 150)
    by_set = Counter((name, spec.controller) for name, spec in specs)
    assert by_set == {("A_historical", "fixed"): 150, ("A_historical", "reactive"): 150,
                      ("B_fresh", "fixed"): 150, ("B_fresh", "reactive"): 150}
    fixed = [(n, s.failure_id, s.severity, s.part, s.seed) for n, s in specs
             if s.controller == "fixed"]
    reactive = [(n, s.failure_id, s.severity, s.part, s.seed) for n, s in specs
                if s.controller == "reactive"]
    assert fixed == reactive  # identical conditions, paired


def test_the_fresh_set_is_valid_balanced_and_disjoint_from_development() -> None:
    _, specs = load_recovery_matrix(Path("experiments/benchmark_recovery.json"))
    fresh = [s for n, s in specs if n == "B_fresh" and s.controller == "fixed"]
    injected = [s for s in fresh if not s.nominal]
    assert len(injected) == 144
    assert {s.seed for s in fresh} == {301, 302, 303, 304, 305}
    parts = Counter(s.part for s in injected)
    assert parts == {"billet": 48, "cylinder": 42, "irregular": 54}
    assert not [s for s in injected if s.part == "cylinder"
                and s.failure_id in ("F02", "F10")]
    for spec in injected:  # every condition is a valid scenario configuration
        plan(FailureScenarioConfig(FailureId(spec.failure_id), Severity(spec.severity),
                                   options=dict(spec.options)), spec.part)


def test_the_runner_checkpoints_resumes_and_pairs(tmp_path: Path) -> None:
    specs = [("T", FailureEpisodeSpec("F15", "medium", "billet", 7)),
             ("T", FailureEpisodeSpec("F15", "medium", "billet", 7,
                                      controller="reactive"))]
    out = tmp_path / "episodes.jsonl"
    first = run_paired(specs[:1], out)
    assert len(first) == 1
    both = run_paired(specs, out, workers=2)  # resumes: only the second runs
    assert len(both) == 2 and len(load_records(out)) == 2
    (paired,) = pair(both)
    assert not paired["exposure_differs"]
    assert paired["fixed"]["evaluation"]["verdict"] == "detected"
    assert paired["reactive"]["evaluation"]["verdict"] in ("recovered", "detected")
