"""Transport-time scenarios (F06, F07, F14) and their detection."""

import math

import numpy as np
import pytest
from failure_helpers import armed, cell, enter

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.detection import episode_symptoms
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.scenarios.setup import handling_geoms
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.symptoms import SymptomKind
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import CycleEpisode, Stage, StageHook, StageRecord


def _carry(c: CncCell, hooks: tuple[StageHook, ...]) -> float:
    """Acquire, then transport; returns the time the transport stage began."""
    enter(Stage.PREPARE_MACHINE, c, hooks)
    assert c.open_for_loading().ok
    enter(Stage.ACQUIRE_WORKPIECE, c, hooks)
    assert all(r.ok for r in c.acquire())
    start = float(c.data.time)
    enter(Stage.TRANSPORT_TO_MACHINE, c, hooks)
    c.enter_machine()
    return start


def test_f06_pulls_the_held_part_down_once_transport_starts() -> None:
    c, injector, hooks = armed(FailureId.F06, Severity.LOW)
    record = injector.log.injections[0]
    transport_start = _carry(c, hooks)
    assert record.activated and record.status == "completed"
    # The vertical lift off the tray is not transport; the load comes after.
    assert record.activation_time_s is not None
    assert record.activation_time_s > transport_start
    assert record.measurements["force_z_n"] == -10.0
    assert record.completion_time_s is not None and record.activation_time_s is not None
    assert math.isclose(record.completion_time_s - record.activation_time_s, 0.5,
                        abs_tol=1.01 * c.model.opt.timestep)
    injector.finish()


def test_f07_lowers_every_part_contact_friction_and_only_that() -> None:
    nominal = cell()
    c, injector, _ = armed(FailureId.F07, Severity.MEDIUM)
    assert injector.ctx is not None
    geoms = handling_geoms(injector.ctx)
    assert c.model.geom("workpiece").id in geoms and len(geoms) > 6
    assert np.all(c.model.geom_friction[geoms, 0] <= 0.3)
    assert np.array_equal(c.model.geom_friction[geoms, 1:],
                          nominal.model.geom_friction[geoms, 1:])
    others = np.setdiff1d(np.arange(c.model.ngeom), geoms)
    assert np.array_equal(c.model.geom_friction[others],
                          nominal.model.geom_friction[others])
    assert np.array_equal(c.model.geom_solref, nominal.model.geom_solref)
    injector.finish()
    assert np.array_equal(c.model.geom_friction, nominal.model.geom_friction)


@pytest.mark.parametrize("target", ["raw_workpiece", "hand"])
def test_f14_applies_a_bounded_force_to_the_chosen_body(target: str) -> None:
    c = cell()
    config = FailureScenarioConfig(FailureId.F14, Severity.MEDIUM,
                                   {"direction_deg": 90.0}, options={"target": target})
    injector = FailureInjector([plan(config, "billet")])
    hooks = injector.attach(c, "billet", 0)
    record = injector.log.injections[0]
    body = c.model.body(target).id
    seen = []
    c.robot.arm.step_hooks.append(
        lambda data: seen.append(float(np.linalg.norm(data.xfrc_applied[body]))))
    _carry(c, hooks)
    assert record.status == "completed"
    assert math.isclose(record.measurements["force_y_n"], 20.0)
    assert max(seen) == pytest.approx(20.0)
    assert not c.data.xfrc_applied.any()
    injector.finish()


def test_f14_rejects_an_unknown_target() -> None:
    config = FailureScenarioConfig(FailureId.F14, Severity.LOW,
                                   options={"target": "door"})
    with pytest.raises(ValueError, match="target"):
        plan(config, "billet")


def test_slip_during_transport_is_detected_from_the_recorded_episode() -> None:
    c = cell()
    config = FailureScenarioConfig(FailureId.F06, Severity.HIGH)
    episode, log = run_injected_cycle(c, "billet", 0,
                                      FailureInjector([plan(config, "billet")]))
    assert not episode.success and episode.failed_stage == "transport_to_machine"
    assert log.injections[0].status == "completed"
    assert log.episode_outcome == "failed at transport_to_machine"
    found = episode_symptoms(episode)
    assert [(s.kind, s.source) for s in found] == [
        (SymptomKind.IN_HAND_SLIP, "transport_to_machine/to_door")]
    assert found[0].measurements["slip_m"] > 0.005
    # The arm holds and hits nothing, but the part does not stay in the
    # hand: measured once the cell has settled (Phase 5), it falls out onto
    # the input tray. Phase 4 ended the episode before it landed and
    # recorded no drop.
    assert not episode.unintended_contacts
    assert episode.dropped
    assert "input_tray" in episode.final_observation["part_supports"]  # type: ignore[operator]


def test_stage_verdicts_without_a_failed_step_are_still_evidence() -> None:
    episode = CycleEpisode("billet", 0, (0.0, 0.0))
    episode.stages.append(StageRecord(
        "verify_grasp", False, "completion condition: part not held by both "
        "fingers", 1.0, 2.0, [{"name": "verify_grasp", "ok": True, "reason": "ok",
                               "start_s": 1.0, "end_s": 2.0}], {}))
    episode.stages.append(StageRecord(
        "clamp", False, "exceeded 20.0 s budget", 2.0, 23.0, [], {}))
    assert [(s.kind, s.source) for s in episode_symptoms(episode)] == [
        (SymptomKind.GRASP_LOST, "verify_grasp"), (SymptomKind.TIMEOUT, "clamp")]
