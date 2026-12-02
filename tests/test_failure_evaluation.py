"""Scoring failure episodes against ground truth."""

import json

import pytest
from failure_helpers import cell

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.evaluation import Verdict, evaluate
from cnc_tending.failures.records import GroundTruthLog, InjectionRecord
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.stopping import TerminalVerdict
from cnc_tending.tending.cycle import CycleEpisode, StageRecord

OBSERVATION: dict[str, object] = {
    "time_s": 0.0, "machine_state": "idle", "door_position_m": 0.0,
    "vise_state": "open", "jaw_forces_n": (0.0, 0.0), "part_on_fixture_base": False,
    "part_position_m": (0.0, 0.0, 0.0), "part_tilt_rad": 0.0,
    "part_extents_m": (0.07, 0.07, 0.07), "part_supports": ("input_tray",),
    "finger_forces_n": (0.0, 0.0), "finger_separation_m": 0.08,
    "tcp_position_m": (0.0, 0.0, 0.0)}


def _log(activation: float | None) -> GroundTruthLog:
    record = InjectionRecord(FailureId.F05, "high", {"force_n": 3.0}, {})
    if activation is not None:
        record.activate(activation)
    return GroundTruthLog([record])


def _episode(success: bool, failure_at: float | None = None, **ground_truth: object
             ) -> CycleEpisode:
    episode = CycleEpisode("billet", 0, (0.0, 0.0), success=success)
    steps = [] if failure_at is None else [
        {"name": "align", "ok": False, "reason": "fingers pushed the part 9.0 mm",
         "start_s": failure_at - 1.0, "end_s": failure_at}]
    episode.stages.append(StageRecord(
        "initialise", failure_at is None, "ok", 0.0, 1.0, steps,
        {**OBSERVATION, "time_s": 1.0}))
    if failure_at is not None:
        episode.failed_stage, episode.reason = "initialise", "step failed"
    for key, value in ground_truth.items():
        setattr(episode, key, value)
    return episode


@pytest.mark.parametrize(("episode", "activation", "verdict", "latency", "alarms"), [
    (_episode(True), 0.5, Verdict.TOLERATED, None, 0),
    (_episode(False, failure_at=2.0), 0.5, Verdict.DETECTED, 1.5, 0),
    (_episode(False, failure_at=0.4), 0.5, Verdict.MISSED, None, 1),
    (_episode(True, dropped=True), 0.5, Verdict.MISSED, None, 0),
    (_episode(True), None, Verdict.NOT_TRIGGERED, None, 0),
])
def test_verdicts(episode: CycleEpisode, activation: float | None, verdict: Verdict,
                  latency: float | None, alarms: int) -> None:
    result = evaluate(episode, _log(activation))
    assert result.verdict is verdict
    assert result.detection_latency_s == latency
    assert result.false_alarms == alarms
    assert result.safe_termination is not episode.dropped
    json.dumps(result.to_dict())


def test_evaluation_needs_exactly_one_injection() -> None:
    with pytest.raises(ValueError, match="exactly one"):
        evaluate(_episode(True), GroundTruthLog([]))


def test_a_refused_load_is_scored_as_detected_with_its_latency() -> None:
    config = FailureScenarioConfig(FailureId.F15, Severity.MEDIUM)
    episode, log = run_injected_cycle(cell(), "billet", 0,
                                      FailureInjector([plan(config, "billet")]))
    result = evaluate(episode, log)
    assert result.verdict is Verdict.DETECTED and result.false_alarms == 0
    activation = log.injections[0].activation_time_s
    assert activation is not None and result.detection_latency_s is not None
    # The machine waits its 2 s readiness timeout before refusing.
    assert 2.0 <= result.detection_latency_s < 2.1
    assert result.safe_termination
    assert result.to_dict()["injection"]["failure_id"] == "F15"  # type: ignore[index]


def test_recovered_and_spurious_symptom_metrics() -> None:
    recovered = _episode(True, failure_at=2.0)
    recovered.resumed_from = ["initialise"]
    recovered.recovery_events = [
        {"action": "retry_grasp", "rejected": [], "escalation": "",
         "result": {"status": "verified"}},
        {"action": "reseat", "rejected": ["machining is running"], "escalation": "",
         "result": None}]
    result = evaluate(recovered, _log(0.5))
    assert result.verdict is Verdict.RECOVERED
    assert result.detection_latency_s == 1.5
    assert (result.recovery_actions, result.recovery_verified,
            result.recovery_rejected) == (1, 1, 1)
    # A symptom after activation in an episode that succeeded without any
    # recovery is spurious evidence (Phase 4's false-alarm measure missed it).
    tolerated = _episode(True, failure_at=2.0)
    spurious = evaluate(tolerated, _log(0.5))
    assert spurious.verdict is Verdict.TOLERATED and spurious.spurious_symptoms == 1
    assert spurious.to_dict()["symptom_onset_measurable"] is False


def test_escalation_and_terminal_outcome_are_scored() -> None:
    episode = _episode(False, failure_at=2.0)
    episode.recovery_events = [{"action": "escalate", "rejected": [],
                                "escalation": "insufficient_clamp_capability",
                                "result": {"status": "verified"}}]
    verdict = TerminalVerdict(False, True, "safe_stop", (), False)
    result = evaluate(episode, _log(0.5), verdict)
    assert result.escalation == "insufficient_clamp_capability"
    assert result.recovery_actions == 0 and result.terminal_category == "safe_stop"
    assert result.safe_termination and not result.manufacturing_completed
