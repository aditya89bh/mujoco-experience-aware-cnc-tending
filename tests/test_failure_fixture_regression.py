"""Loading under the fixture-side scenarios (development seed 0, billet).

Pins the outcome from acquisition through clamping for F04, F08, F09,
F10 and F12 at every severity: the first failing step and the symptoms
the controller's and the machine's reports evidence. A tolerated
condition must end clamped. No recovery is attempted. The benchmark uses
separate evaluation seeds.
"""

import pytest
from failure_helpers import armed, load

from cnc_tending.failures.detection import symptoms
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.failures.taxonomy import FailureId as F
from cnc_tending.machine.controller import MachineState

L, M, H = Severity.LOW, Severity.MEDIUM, Severity.HIGH
OK: tuple[str, frozenset[K]] = ("ok", frozenset())
EXPECTED = {
    (F.F04, L): OK,
    (F.F04, M): ("insert", frozenset({K.IN_HAND_SLIP})),
    (F.F04, H): ("insert", frozenset({K.IN_HAND_SLIP})),
    (F.F08, L): OK, (F.F08, M): OK,
    (F.F08, H): ("enter_machine", frozenset({K.UNEXPECTED_CONTACT})),
    (F.F09, L): ("insert", frozenset({K.UNEXPECTED_CONTACT})),
    (F.F09, M): ("insert", frozenset({K.UNEXPECTED_CONTACT})),
    (F.F09, H): ("insert", frozenset({K.UNEXPECTED_CONTACT})),
    (F.F10, L): OK, (F.F10, M): OK,
    (F.F10, H): ("verify_seating", frozenset({K.ORIENTATION_ERROR})),
    (F.F12, L): OK,
    (F.F12, M): ("clamp", frozenset({K.POSE_ERROR, K.MACHINE_FAULT})),
    (F.F12, H): ("clamp", frozenset({K.POSE_ERROR, K.MACHINE_FAULT})),
}


@pytest.mark.parametrize(("failure", "severity"), list(EXPECTED))
def test_loading_outcome_and_detection(failure: F, severity: Severity) -> None:
    c, injector, hooks = armed(failure, severity)
    results = load(c, hooks)
    record = injector.finish().injections[0]
    assert record.activated and record.status == "completed"
    failed = next((r for r in results if not r.ok), None)
    stage, kinds = EXPECTED[failure, severity]
    assert (failed.stage if failed else "ok") == stage, failed
    assert {s.kind for s in symptoms(results)} == kinds
    if failed is None:
        assert c.machine.state is MachineState.CLAMPED
