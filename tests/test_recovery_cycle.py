"""Reactive recovery inside the tending cycle, with checkpoint resumption."""

from dataclasses import asdict

from failure_helpers import cell

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.controller import controller
from cnc_tending.tending.cycle import CycleEpisode, run_cycle


def _run(failure: FailureId, severity: Severity) -> CycleEpisode:
    injector = FailureInjector([plan(FailureScenarioConfig(failure, severity),
                                     "billet")])
    episode, _ = run_injected_cycle(cell(machining_s=5.0), "billet", 0, injector,
                                    controller("reactive"))
    return episode


def test_a_recovered_failure_completes_the_whole_cycle() -> None:
    episode = _run(FailureId.F02, Severity.MEDIUM)
    assert episode.success, episode.reason
    assert episode.resumed_from == ["acquire_workpiece"]
    stages = [s.stage for s in episode.stages]
    assert stages[:3] == ["initialise", "acquire_workpiece", "verify_grasp"]
    assert stages.count("machining") == 1 and stages[-1] == "final_verification"
    assert episode.recovery_events[0]["action"] == "retry_grasp"
    assert not episode.dropped and not episode.unintended_contacts


def test_a_persistent_fault_ends_in_escalation_with_the_cycle_failed() -> None:
    episode = _run(FailureId.F11, Severity.MEDIUM)
    assert not episode.success and episode.failed_stage == "clamp"
    actions = [e["action"] for e in episode.recovery_events]
    assert actions == ["retry_clamp", "escalate"]
    assert "machining" not in [s.stage for s in episode.stages]


def test_without_a_failure_the_reactive_cycle_equals_the_fixed_one() -> None:
    fixed = asdict(run_cycle(cell(), "billet", 0))
    reactive = asdict(run_cycle(cell(), "billet", 0,
                                recovery=controller("reactive")))
    for record in (fixed, reactive):
        record.pop("wall_time_s")
    assert reactive.pop("recovery_events") == []
    fixed.pop("recovery_events")
    assert reactive == fixed
