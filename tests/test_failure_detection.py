"""Detection from controller-visible observations, and the result model."""

import pytest
from failure_helpers import cell

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.detection import detect, observation_symptoms
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.failures.taxonomy import FailureId as F
from cnc_tending.tending.cycle import CycleEpisode, StageRecord, run_cycle


@pytest.fixture(scope="module")
def nominal() -> CycleEpisode:
    episode = run_cycle(cell(), "billet", 0)
    assert episode.success
    return episode


def _episode(failure: F, severity: Severity) -> CycleEpisode:
    config = FailureScenarioConfig(failure, severity)
    episode, _ = run_injected_cycle(cell(), "billet", 0,
                                    FailureInjector([plan(config, "billet")]))
    return episode


def test_a_nominal_cycle_shows_no_observation_symptoms(nominal: CycleEpisode) -> None:
    assert observation_symptoms(nominal) == []


def test_lost_grasp_is_visible_in_the_observations() -> None:
    found = observation_symptoms(_episode(F.F06, Severity.HIGH))
    assert [(s.kind, s.source) for s in found] == [
        (K.GRASP_LOST, "transport_to_machine/observation")]


def test_blocked_door_is_visible_in_the_observations() -> None:
    found = observation_symptoms(_episode(F.F13, Severity.MEDIUM))
    assert {(s.kind, s.source) for s in found} == {
        (K.MACHINE_FAULT, "prepare_machine/observation"),
        (K.DOOR_POSITION, "prepare_machine/observation")}
    door = next(s for s in found if s.kind is K.DOOR_POSITION)
    assert door.message == "door at 0.250 m"


def _observation(**changes: object) -> dict[str, object]:
    base: dict[str, object] = {
        "time_s": 0.0, "machine_state": "idle", "door_position_m": 0.0,
        "vise_state": "open", "jaw_forces_n": (0.0, 0.0),
        "part_on_fixture_base": False, "part_position_m": (0.0, 0.0, 0.0),
        "part_tilt_rad": 0.0, "part_extents_m": (0.07, 0.07, 0.07),
        "part_supports": ("input_tray",), "finger_forces_n": (0.0, 0.0),
        "finger_separation_m": 0.08, "tcp_position_m": (0.0, 0.0, 0.0)}
    return {**base, **changes}


def test_detection_result_merges_both_sources_in_time_order() -> None:
    episode = CycleEpisode("billet", 0, (0.0, 0.0))
    episode.stages.append(StageRecord("initialise", True, "ok", 0.0, 1.0, [],
                                      _observation(time_s=1.0)))
    episode.stages.append(StageRecord(
        "acquire_workpiece", False, "step failed", 1.0, 9.0,
        [{"name": "lift", "ok": False, "reason": "part slipped 6.0 mm in the grasp",
          "start_s": 8.0, "end_s": 9.0}],
        _observation(time_s=9.0, finger_forces_n=(19.0, 0.0))))
    result = detect(episode)
    assert result.detected and result.first is not None
    assert [(s.kind, s.source) for s in result.symptoms] == [
        (K.IN_HAND_SLIP, "acquire_workpiece/lift"),
        (K.GRASP_LOST, "acquire_workpiece/observation")]
    assert result.kinds == {K.IN_HAND_SLIP, K.GRASP_LOST}
    record = result.to_dict()
    assert record["first_time_s"] == 9.0 and record["first_kind"] == "in_hand_slip"
    assert record["kinds"] == ["grasp_lost", "in_hand_slip"]


def test_nothing_detected_is_an_empty_result(nominal: CycleEpisode) -> None:
    result = detect(nominal)
    assert not result.detected and result.first is None
    assert result.to_dict()["first_time_s"] is None


def test_a_clamped_part_carried_by_both_jaws_is_supported() -> None:
    # Regression (benchmark Run 1, F04 and F07 low on seed 202): after
    # clamping, base contact dropped to zero while both jaws held the part,
    # and the monitor wrongly reported missing support in a successful cycle.
    episode = CycleEpisode("billet", 0, (0.0, 0.0))
    common = {"vise_state": "clamped", "door_position_m": 0.48,
              "machine_state": "clamped", "time_s": 40.0}
    episode.stages.append(StageRecord("clamp", True, "ok", 30.0, 40.0, [],
        _observation(**common, part_supports=("vise_fixed_jaw", "jaw"))))
    assert observation_symptoms(episode) == []
    # One jaw alone, or no contact at all, is still missing support.
    for supports in (("jaw",), ()):
        episode.stages[0] = StageRecord("clamp", True, "ok", 30.0, 40.0, [],
                                        _observation(**common, part_supports=supports))
        assert [s.kind for s in observation_symptoms(episode)] == [K.SUPPORT_MISSING]
