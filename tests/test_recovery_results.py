"""Recovery action results distinguish attempted, completed and verified."""

import json

import pytest

from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.results import ActionResult
from cnc_tending.recovery.results import ActionStatus as S


def test_status_ladder() -> None:
    rejected = ActionResult(A.RETRY_CLAMP, "clamp", S.REJECTED, "not eligible",
                            ("part not seated",))
    attempted = ActionResult(A.RETRY_GRASP, "acquire_workpiece", S.ATTEMPTED,
                             "planning failed", start_s=1.0, end_s=1.0)
    completed = ActionResult(A.RETRY_GRASP, "acquire_workpiece", S.COMPLETED,
                             "finger width 70 mm", start_s=1.0, end_s=4.0,
                             retry_eligible=True)
    verified = ActionResult(A.RETRY_GRASP, "acquire_workpiece", S.VERIFIED, "ok",
                            start_s=4.0, end_s=7.5, resume_stage="verify_grasp",
                            measurements={"left_force_n": 18.0})
    assert [r.attempted for r in (rejected, attempted, completed, verified)] == [
        False, True, True, True]
    assert [r.completed for r in (rejected, attempted, completed, verified)] == [
        False, False, True, True]
    assert [r.verified for r in (rejected, attempted, completed, verified)] == [
        False, False, False, True]
    assert verified.duration_s == 3.5
    assert verified.entry().verified and not completed.entry().verified
    json.dumps(verified.to_dict())


@pytest.mark.parametrize("kwargs", [
    {"status": S.REJECTED},                                 # no reasons given
    {"status": S.COMPLETED, "resume_stage": "clamp"},       # not verified
    {"status": S.VERIFIED, "start_s": 2.0, "end_s": 1.0},   # time reversed
    {"status": S.VERIFIED, "measurements": {"x": float("nan")}},
])
def test_inconsistent_results_are_rejected(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        ActionResult(A.RESEAT, "seat_workpiece", **kwargs)  # type: ignore[arg-type]
