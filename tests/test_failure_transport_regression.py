"""Transport under F06, F07 and F14 (development seed 0, billet).

Pins the measured outcome from acquisition through clamping: the first
failing step and the symptoms the controller reports evidence. A
tolerated disturbance must leave the part seated and clamped. The
benchmark uses separate evaluation seeds.
"""

import pytest
from failure_helpers import cell, enter

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.detection import symptoms
from cnc_tending.failures.engine import FailureInjector
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.failures.taxonomy import FailureId as F
from cnc_tending.machine.controller import MachineState
from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.tending.cycle import Stage

L, M, H = Severity.LOW, Severity.MEDIUM, Severity.HIGH
SLIP = ("to_door", frozenset({K.IN_HAND_SLIP}))
OK: tuple[str, frozenset[K]] = ("ok", frozenset())
CASES = [
    (F.F06, L, "", OK), (F.F06, M, "", SLIP), (F.F06, H, "", SLIP),
    (F.F07, H, "", OK),
    (F.F14, M, "raw_workpiece", OK), (F.F14, H, "raw_workpiece", SLIP),
    (F.F14, H, "hand", OK),
]


@pytest.mark.parametrize(("failure", "severity", "target", "expected"), CASES)
def test_transport_outcome_and_detection(failure: F, severity: Severity, target: str,
                                         expected: tuple[str, frozenset[K]]) -> None:
    c = cell()
    options = {"target": target} if target else {}
    injector = FailureInjector([plan(FailureScenarioConfig(
        failure, severity, options=options), "billet")])
    hooks = injector.attach(c, "billet", 0)
    results: list[StageResult] = []
    for stage, step in ((Stage.PREPARE_MACHINE, c.open_for_loading),
                        (Stage.ACQUIRE_WORKPIECE, c.acquire),
                        (Stage.TRANSPORT_TO_MACHINE, c.enter_machine),
                        (Stage.SEAT_WORKPIECE, c.insert),
                        (Stage.SEAT_WORKPIECE, c.verify_contact),
                        (Stage.SEAT_WORKPIECE, c.release_on_fixture),
                        (Stage.SEAT_WORKPIECE, c.verify_seating),
                        (Stage.CLAMP, c.clamp)):
        enter(stage, c, hooks)
        outcome = step()
        batch = outcome if isinstance(outcome, list) else [outcome]
        results += batch
        if not all(r.ok for r in batch):
            break
    record = injector.finish().injections[0]
    assert record.activated and record.status == "completed"
    failed = next((r for r in results if not r.ok), None)
    stage_name, kinds = expected
    assert (failed.stage if failed else "ok") == stage_name, failed
    assert {s.kind for s in symptoms(results)} == kinds
    if failed is None:
        assert c.machine.state is MachineState.CLAMPED
    else:  # the part is not dropped: it is still in the gripper (after a
        # slip it may bear on one finger only)
        contact = c.robot.gripper.contact()
        assert max(contact.left_force_n, contact.right_force_n) > 0.0
        assert not c.robot.touching("input_tray")
