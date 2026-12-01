"""Recovery lifecycle transitions and the recovery package's boundaries."""

import ast
from pathlib import Path

import pytest

from cnc_tending.recovery.lifecycle import ALLOWED, TERMINAL, RecoveryLifecycle
from cnc_tending.recovery.lifecycle import RecoveryPhase as P

RECOVERY = Path(__file__).resolve().parents[1] / "src" / "cnc_tending" / "recovery"
# Symptoms and their derivation are controller-observable evidence; every
# other part of the failure framework is ground truth or injection.
ALLOWED_FAILURE_MODULES = {"cnc_tending.failures.symptoms",
                           "cnc_tending.failures.detection"}


def test_a_successful_recovery_path() -> None:
    life = RecoveryLifecycle()
    for t, phase in enumerate((P.ASSESSMENT, P.ACTION_PROPOSED, P.ELIGIBILITY_CHECKED,
                               P.ACTION_EXECUTING, P.OUTCOME_VERIFICATION,
                               P.TASK_RESUMPTION)):
        life.move(phase, float(t))
    assert life.finished and life.resumed and len(life.history) == 6


def test_a_rejected_proposal_and_an_escalation() -> None:
    life = RecoveryLifecycle()
    for phase in (P.ASSESSMENT, P.ACTION_PROPOSED, P.ELIGIBILITY_CHECKED,
                  P.ACTION_PROPOSED, P.ELIGIBILITY_CHECKED, P.ESCALATION,
                  P.SAFE_TERMINATION):
        life.move(phase, 0.0)
    assert life.finished and not life.resumed


@pytest.mark.parametrize(("start", "target"), [
    (P.FAILURE_OBSERVED, P.ACTION_EXECUTING),     # no assessment or eligibility
    (P.ACTION_PROPOSED, P.ACTION_EXECUTING),      # eligibility cannot be skipped
    (P.ACTION_EXECUTING, P.TASK_RESUMPTION),      # verification cannot be skipped
    (P.SAFE_TERMINATION, P.ASSESSMENT),           # terminal
])
def test_invalid_transitions_are_refused(start: P, target: P) -> None:
    life = RecoveryLifecycle(start)
    with pytest.raises(ValueError):
        life.move(target, 0.0)
    assert life.phase is start


def test_every_phase_has_a_transition_rule_and_terminals_are_final() -> None:
    assert set(ALLOWED) == set(P)
    assert all(not ALLOWED[p] for p in TERMINAL)


def test_recovery_code_reads_no_ground_truth() -> None:
    for module in sorted(RECOVERY.rglob("*.py")):
        tree = ast.parse(module.read_text())
        for node in ast.walk(tree):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom)
                     else [])
            for name in names:
                if name.startswith("cnc_tending.failures"):
                    assert name in ALLOWED_FAILURE_MODULES, (module.name, name)
