"""The pre-declared paired recovery benchmark."""

import math
from collections import Counter
from pathlib import Path
from typing import Any

from cnc_tending.analysis.recovery_benchmark import (
    analyse,
    load_records,
    load_recovery_matrix,
    mcnemar_exact,
    pair,
    run_paired,
    wilson,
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


def test_wilson_and_exact_mcnemar() -> None:
    interval = wilson(8, 10)
    assert math.isclose(interval["low"], 0.4902, abs_tol=1e-3)
    assert math.isclose(interval["high"], 0.9433, abs_tol=1e-3)
    assert math.isnan(wilson(0, 0)["rate"])
    assert mcnemar_exact(0, 0) == 1.0
    assert math.isclose(mcnemar_exact(0, 10), 2 / 2 ** 10)
    assert math.isclose(mcnemar_exact(3, 3), 1.0)


def _record(controller: str, failure: str, verdict: str, category: str,
            seed: int = 1, actions: int = 0, escalation: str = "") -> dict[str, Any]:
    spec = {"failure_id": failure, "severity": "low", "part": "billet",
            "seed": seed, "controller": controller}
    severity = "low" if failure else "-"
    key = f"S|{controller}|{failure or 'control'}|{severity}|billet|{seed}"
    evaluation = None if not failure else {
        "verdict": verdict, "injection": {"activation_time_s": 1.0},
        "recovery_actions": actions, "recovery_verified": actions,
        "recovery_rejected": 0, "escalation": escalation, "false_alarms": 0,
        "spurious_symptoms": 0, "detection_latency_s": 2.0}
    return {"key": key, "set": "S", "spec": spec, "success": category == "completed",
            "cycle_time_s": 120.0 if failure else 110.0, "reason": "",
            "dropped": False, "unintended_contacts": [],
            "terminal": {"category": category}, "evaluation": evaluation}


def test_analysis_pairs_controllers_and_reports_denominators() -> None:
    records = [
        _record("fixed", "F02", "detected", "safe_stop"),
        _record("reactive", "F02", "recovered", "completed", actions=1),
        _record("fixed", "F11", "detected", "safe_stop", seed=2),
        _record("reactive", "F11", "detected", "safe_stop", seed=2, actions=1,
                escalation="insufficient_clamp_capability"),
        _record("fixed", "", "", "completed", seed=3),
        _record("reactive", "", "", "completed", seed=3),
    ]
    result = analyse(records)["S"]
    reactive = result["controllers"]["reactive"]["summary"]
    assert reactive["manufacturing_completed"]["k"] == 1
    assert reactive["manufacturing_completed"]["n"] == 2
    assert reactive["recovery_attempted"]["n"] == 2  # of harmed episodes
    assert reactive["recovery_succeeded"]["k"] == 1
    assert reactive["safe_escalation"]["k"] == 1
    assert reactive["added_cycle_s_when_recovered"]["mean"] == 10.0
    paired = result["paired_completion"]
    assert (paired["pairs"], paired["reactive_only"], paired["fixed_only"]) == (2, 1, 0)
    assert paired["mcnemar_exact_p"] == 1.0
