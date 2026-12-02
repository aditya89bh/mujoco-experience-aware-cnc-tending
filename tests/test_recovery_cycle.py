"""Reactive recovery inside the tending cycle, with checkpoint resumption."""

from dataclasses import asdict

from failure_helpers import cell

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.stopping import terminal_verdict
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


def test_a_nominal_cycle_terminates_completed() -> None:
    c = cell()
    episode = run_cycle(c, "billet", 0, recovery=controller("reactive"))
    verdict = terminal_verdict(c, episode)
    assert verdict.category == "completed" and verdict.manufacturing_completed


def test_a_part_falling_when_the_task_stops_is_measured() -> None:
    # F06 high under the fixed controller: the slip stops the carry and
    # the part falls out of the hand onto the tray afterwards. Phase 4
    # ended the episode before it landed; the settled end state shows it.
    c = cell()
    injector = FailureInjector([plan(FailureScenarioConfig(
        FailureId.F06, Severity.HIGH), "billet")])
    episode, _ = run_injected_cycle(c, "billet", 0, injector)
    verdict = terminal_verdict(c, episode)
    assert episode.dropped and verdict.category == "unsafe_stop"
    assert not verdict.manufacturing_completed
    assert "input_tray" in episode.final_observation["part_supports"]  # type: ignore[operator]


def test_a_recovery_error_stops_the_cycle_safely() -> None:
    class Broken:
        def on_failure(self, cell: object, record: object) -> str | None:
            raise RuntimeError("policy crashed")

        def events(self) -> list[dict[str, object]]:
            return []

    c = cell()
    injector = FailureInjector([plan(FailureScenarioConfig(
        FailureId.F02, Severity.MEDIUM), "billet")])
    episode, _ = run_injected_cycle(c, "billet", 0, injector, Broken())
    assert not episode.success and "recovery error" in episode.reason
    assert terminal_verdict(c, episode).category == "safe_stop"


def test_a_45_degree_yawed_billet_is_recovered_and_completed() -> None:
    # Regression (recovery benchmark Run 1, found on the F02 high
    # demonstration): turning the wrist to the carry orientation just above
    # the tray swept the part into it and recovery escalated. The turn now
    # rises clear of the tray in the same collision-checked move.
    episode = _run(FailureId.F02, Severity.HIGH)
    assert episode.success, episode.reason
    assert episode.resumed_from == ["acquire_workpiece"]
