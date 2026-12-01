"""Disturbances during acquisition (F05) and their detection."""

import math

from failure_helpers import armed, enter

from cnc_tending.failures.detection import symptoms
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.tending.cycle import Stage


def test_f05_pushes_the_part_during_grasp_descent_for_a_bounded_time() -> None:
    c, injector, hooks = armed(FailureId.F05, Severity.HIGH, direction_deg=0.0)
    record = injector.log.injections[0]
    assert not record.activated  # waits for the grasp descent event
    enter(Stage.INITIALISE, c, hooks)
    enter(Stage.ACQUIRE_WORKPIECE, c, hooks)
    results = c.acquire()
    align = next(r for r in results if r.stage == "align")
    assert record.activated and record.status == "completed"
    assert record.activation_time_s is not None
    assert align.start_s <= record.activation_time_s <= align.end_s
    assert record.completion_time_s is not None
    assert math.isclose(record.completion_time_s - record.activation_time_s, 0.1,
                        abs_tol=c.model.opt.timestep * 1.01)
    assert math.isclose(record.measurements["force_x_n"], 3.0)
    body = c.model.body("raw_workpiece").id
    assert not c.data.xfrc_applied[body].any()
    injector.finish()


def test_grasp_failure_messages_map_to_observable_symptoms() -> None:
    def kinds(stage: str, reason: str, **metrics: float) -> list[K]:
        return [s.kind for s in symptoms([StageResult(stage, False, reason, 0.0, 1.0,
                                                      metrics)])]

    assert kinds("align", "TCP tracking error 20.1 mm at t=1.002 s; fingers "
                 "pushed the part 6.8 mm") == [K.TRACKING_ERROR, K.PART_PUSHED]
    assert kinds("align", "unexpected contact workpiece/link0 (depth 3.1 mm)") == [
        K.UNEXPECTED_CONTACT]
    assert kinds("close_and_verify", "finger width 70.0 mm, expected 75.4") == [
        K.FINGER_SEPARATION_INVALID]
    assert kinds("close_and_verify", "part not touched by both fingers "
                 "(separation 0.0 mm)") == [K.FINGER_CONTACT_MISSING]
    assert kinds("close_and_verify", "finger force 3.0 N below 10.0 N") == [
        K.GRASP_FORCE_LOW]
    assert kinds("lift", "part still touching its support") == [K.LIFT_FAILED]
    assert kinds("lift", "part slipped 6.1 mm in the grasp") == [K.IN_HAND_SLIP]
    assert kinds("approach", "planning: ik failed at 0.65 of segment") == [
        K.PLANNING_FAILED]
    assert symptoms([StageResult("align", True, "ok", 0.0, 1.0)]) == []
    # The recorded step dictionaries of an episode give the same evidence.
    step = {"name": "lift", "ok": False, "reason": "part slipped 6.1 mm in the grasp",
            "start_s": 1.0, "end_s": 2.5, "slip_m": 0.0061}
    (found,) = symptoms([step])
    assert found.kind is K.IN_HAND_SLIP and found.time_s == 2.5
    assert found.measurements == {"slip_m": 0.0061}


def test_pushed_part_is_detected_by_the_controller_not_by_ground_truth() -> None:
    c, injector, hooks = armed(FailureId.F05, Severity.HIGH, direction_deg=0.0)
    enter(Stage.INITIALISE, c, hooks)
    results = c.acquire()
    injector.finish()
    found = {s.kind for s in symptoms(results)}
    assert K.PART_PUSHED in found
    assert all(s.source == "align" for s in symptoms(results))
