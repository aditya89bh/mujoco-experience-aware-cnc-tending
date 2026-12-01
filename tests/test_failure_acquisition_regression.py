"""Acquisition under the setup and grasp-time scenarios (development seed 0).

Pins the measured outcome of each scenario and severity on the billet:
the first failing step and the symptoms the controller's own reports
evidence. No recovery is attempted; a failure must be detected, not
avoided. These are development conditions; the benchmark uses separate
evaluation seeds.
"""

import pytest
from failure_helpers import armed, enter

from cnc_tending.failures.detection import symptoms
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.failures.taxonomy import FailureId as F
from cnc_tending.tending.cycle import Stage

L, M, H = Severity.LOW, Severity.MEDIUM, Severity.HIGH
OK: tuple[str, frozenset[K]] = ("ok", frozenset())
PUSHED = frozenset({K.PART_PUSHED, K.TRACKING_ERROR})
EXPECTED = {
    (F.F01, L): OK, (F.F01, M): OK, (F.F01, H): OK,
    (F.F02, L): ("close_and_verify", frozenset({K.FINGER_SEPARATION_INVALID})),
    (F.F02, M): ("close_and_verify", frozenset({K.FINGER_SEPARATION_INVALID})),
    (F.F02, H): ("align", PUSHED),
    (F.F03, L): OK, (F.F03, M): OK,
    (F.F03, H): ("align", frozenset({K.PLANNING_FAILED})),
    (F.F05, L): OK, (F.F05, M): ("align", PUSHED), (F.F05, H): ("align", PUSHED),
}


@pytest.mark.parametrize(("failure", "severity"), list(EXPECTED))
def test_acquisition_outcome_and_detection(failure: F, severity: Severity) -> None:
    c, injector, hooks = armed(failure, severity)
    enter(Stage.INITIALISE, c, hooks)
    enter(Stage.ACQUIRE_WORKPIECE, c, hooks)
    results = c.acquire()
    log = injector.finish()
    record = log.injections[0]
    assert record.activated and record.status == "completed"
    failed = next((r for r in results if not r.ok), None)
    stage, kinds = EXPECTED[failure, severity]
    assert (failed.stage if failed else "ok") == stage, failed
    assert {s.kind for s in symptoms(results)} == kinds
    if failed is None:  # a tolerated variation leaves a verified grasp
        assert c.robot.held is not None and c.robot.gripper.contact().both
