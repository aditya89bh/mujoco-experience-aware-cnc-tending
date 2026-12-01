"""Transport recovery under F06, F07 and F14 (development seed 0, billet).

After a failed carry the arm stabilises; if the part is still held the
carry is replanned, otherwise the part is regrasped (from a support) and
carried again. Pins what each case needs and achieves, including cases
recovery cannot save.
"""

import pytest
from failure_helpers import cell, load

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId as F
from cnc_tending.recovery.safety import PartControl, safety_context
from cnc_tending.recovery.transport import regrasp, replan_transport, stabilise

L, M, H = Severity.LOW, Severity.MEDIUM, Severity.HIGH
CASES = {
    (F.F06, L, ""): "nominal",
    (F.F06, M, ""): "regrasped",
    (F.F06, H, ""): "regrasped",
    (F.F07, H, ""): "nominal",
    (F.F14, M, "raw_workpiece"): "nominal",
    (F.F14, H, "raw_workpiece"): "unrecoverable",   # part thrown off any support
    (F.F14, H, "hand"): "nominal",
}


@pytest.mark.parametrize(("failure", "severity", "target"), list(CASES))
def test_transport_recovery(failure: F, severity: Severity, target: str) -> None:
    c = cell()
    options = {"target": target} if target else {}
    injector = FailureInjector([plan(FailureScenarioConfig(failure, severity,
                                                           options=options), "billet")])
    hooks = injector.attach(c, "billet", 0)
    assert all(r.ok for r in load(c, hooks, until="lift"))
    if all(r.ok for r in c.enter_machine()):
        outcome = "nominal"
    else:
        stage = "transport_to_machine"
        held = stabilise(c, stage)
        if held.verified:
            outcome = "replanned" if replan_transport(c, stage).verified else \
                "unrecoverable"
        else:
            again = regrasp(c, stage, [])
            outcome = "regrasped" if again.verified and replan_transport(
                c, stage).verified else "unrecoverable"
    injector.finish()
    assert outcome == CASES[failure, severity, target]
    if outcome != "unrecoverable":  # carried to the door, part held securely
        assert safety_context(c).part_control is PartControl.HELD
