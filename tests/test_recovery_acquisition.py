"""Acquisition recovery under F01, F02, F03 and F05 (development seed 0).

The nominal acquisition runs first, as in the cycle; if it fails, up to
two grasp retries follow. Pins what is recovered and what is not:
unrecoverable cases are part of the result, not test failures.
"""

import pytest
from failure_helpers import armed, enter

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId as F
from cnc_tending.recovery.grasp import TriedGrasp, retry_grasp, verify_grasp_hold
from cnc_tending.recovery.results import ActionStatus
from cnc_tending.tending.cycle import Stage

L, M, H = Severity.LOW, Severity.MEDIUM, Severity.HIGH
NOMINAL, RECOVERED, UNRECOVERABLE = "nominal", "recovered", "unrecoverable"
EXPECTED = {
    (F.F01, L): NOMINAL, (F.F01, M): NOMINAL, (F.F01, H): NOMINAL,
    (F.F02, L): RECOVERED, (F.F02, M): RECOVERED, (F.F02, H): RECOVERED,
    (F.F03, L): NOMINAL, (F.F03, M): NOMINAL,
    (F.F03, H): UNRECOVERABLE,   # tray 60 mm out: no reachable descent
    (F.F05, L): NOMINAL, (F.F05, M): RECOVERED, (F.F05, H): RECOVERED,
}


@pytest.mark.parametrize(("failure", "severity"), list(EXPECTED))
def test_acquisition_recovery(failure: F, severity: Severity) -> None:
    c, injector, hooks = armed(failure, severity)
    enter(Stage.INITIALISE, c, hooks)
    enter(Stage.ACQUIRE_WORKPIECE, c, hooks)
    if all(r.ok for r in c.acquire()):
        outcome = NOMINAL
    else:
        tried: list[TriedGrasp] = []
        results = [retry_grasp(c, "acquire_workpiece", tried) for _ in range(2)
                   if not tried or not c.robot.gripper.contact().both]
        verified = [r for r in results if r.verified]
        outcome = RECOVERED if verified else UNRECOVERABLE
        if verified:  # recovered means a measured grasp, not a finished motion
            assert verify_grasp_hold(c, verified[0].measurements["width_m"]).ok
        else:
            assert all(r.status is not ActionStatus.VERIFIED for r in results)
    injector.finish()
    assert outcome == EXPECTED[failure, severity]
