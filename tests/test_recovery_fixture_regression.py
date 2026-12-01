"""Fixture recovery under F04, F08, F09, F10 and F12 (development seed 0).

A loading failure is followed by fixture recovery (recovery_helpers).
Pins what is recovered and what is not, and that machining can never
start without valid seating and clamping: an unrecovered part leaves the
machine unclamped, and the door cannot close for machining.
"""

import pytest
from failure_helpers import armed, load
from recovery_helpers import recover_loading

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId as F
from cnc_tending.machine.controller import InterlockError, MachineState

L, M, H = Severity.LOW, Severity.MEDIUM, Severity.HIGH
EXPECTED = {
    (F.F04, L): "nominal", (F.F04, M): "recovered", (F.F04, H): "recovered",
    (F.F08, L): "nominal", (F.F08, M): "nominal", (F.F08, H): "recovered",
    # Debris stays under the seat: recovery does not remove injected objects.
    (F.F09, L): "unrecoverable", (F.F09, M): "unrecoverable",
    (F.F09, H): "unrecoverable",
    (F.F10, L): "nominal", (F.F10, M): "nominal", (F.F10, H): "recovered",
    (F.F12, L): "nominal", (F.F12, M): "recovered",
    (F.F12, H): "unrecoverable",   # the part is thrown 32 mm off the seat
}


@pytest.mark.parametrize(("failure", "severity"), list(EXPECTED))
def test_fixture_recovery(failure: F, severity: Severity) -> None:
    c, injector, hooks = armed(failure, severity)
    results = load(c, hooks)
    failed = next((r for r in results if not r.ok), None)
    outcome = "nominal" if failed is None else recover_loading(c, failed)
    injector.finish()
    assert outcome == EXPECTED[failure, severity]
    if outcome == "unrecoverable":
        assert c.machine.state is not MachineState.CLAMPED
        with pytest.raises(InterlockError):
            c.machine.close_door()
        with pytest.raises(InterlockError):
            c.machine.start_machining()
    else:
        assert c.machine.state is MachineState.CLAMPED
        assert c.machine.correctly_seated()
