"""Detection from controller-visible observations, and the result model."""

import pytest
from failure_helpers import cell

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.detection import observation_symptoms
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.failures.taxonomy import FailureId as F
from cnc_tending.tending.cycle import CycleEpisode, run_cycle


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
