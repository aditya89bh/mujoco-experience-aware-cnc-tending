"""Recording hooks on the recovery lifecycle (real episodes, seed 0)."""

from failure_helpers import armed

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.outcome import ActionLevel
from cnc_tending.memory.recording import EpisodeRecorder, RecordingController
from cnc_tending.recovery.controller import RecoveryController
from cnc_tending.recovery.reactive import ReactivePolicy
from cnc_tending.tending.cycle import CycleEpisode, run_cycle


def run(failure: FailureId, severity: Severity,
        handler: RecoveryController) -> CycleEpisode:
    cell, injector, hooks = armed(failure, severity)
    try:
        return run_cycle(cell, "billet", 0, stage_hooks=hooks, recovery=handler)
    finally:
        injector.finish()


def test_recording_captures_without_changing_recovery() -> None:
    recorder = EpisodeRecorder("ep-test", "reactive-v1", "cfg")
    recorded = run(FailureId.F05, Severity.MEDIUM,
                   RecordingController(ReactivePolicy(), recorder))
    plain = run(FailureId.F05, Severity.MEDIUM, RecoveryController(ReactivePolicy()))
    assert recorded.recovery_events == plain.recovery_events
    assert recorded.cycle_time_s == plain.cycle_time_s
    assert recorded.success and recorder.errors == []
    executed = [e for e in recorder.experiences if e.after is not None]
    assert [e.action.action for e in executed] == ["retry_grasp"]
    attempt = executed[0]
    assert attempt.before.stage == "acquire_workpiece"
    assert attempt.before.symptoms                 # what the policy saw
    assert attempt.outcome.level is ActionLevel.VERIFIED and attempt.outcome.resumed
    assert attempt.after is not None and attempt.after.part_control == "held"
    assert [e.identity.attempt_index for e in recorder.experiences] == list(
        range(len(recorder.experiences)))
