"""The reactive controller is frozen as the Phase 5 baseline (v1).

Phases 6-7 compare memory controllers against the benchmarked reactive
controller (docs/RECOVERY.md, "Frozen baseline"). These tests fail if its
configuration or recovery code changes, so a change to the baseline
cannot happen silently. If it must change, re-run the paired benchmark,
record the result as a new baseline version, and update these values.
The controller registry (controller.py) and the package __init__ are
excluded so that new controllers can be added beside it.
"""

import hashlib
from pathlib import Path

from cnc_tending.recovery import reactive
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.budgets import RecoveryBudget
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.fixture import ENTRY_RAISES_M
from cnc_tending.recovery.reactive import REPEAT_LIMITS, ReactivePolicy
from cnc_tending.tending.cycle import TERMINAL_SETTLE_S

BASELINE_VERSION = "reactive-v1"
BASELINE_SOURCE_SHA256 = (
    "e19c00c9b760eb5d6c7cc776ab51da9c194a0aa5c1ae3e88ac9a17e007bb9a67"
)
EXCLUDED = {"__init__.py", "controller.py"}


def recovery_source_digest() -> str:
    package = Path(reactive.__file__).parent
    digest = hashlib.sha256()
    for path in sorted(package.glob("*.py")):
        if path.name in EXCLUDED:
            continue
        digest.update(path.name.encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def reactive_controller_budget() -> RecoveryBudget:
    handler = controller("reactive")
    assert handler is not None
    return handler.coordinator.budget


def test_budget_is_the_benchmarked_one() -> None:
    assert reactive_controller_budget() == RecoveryBudget(
        total_attempts=8, stage_attempts=5, action_attempts=3,
        planning_attempts=6, time_s=300.0)


def test_policy_parameters_are_the_benchmarked_ones() -> None:
    assert REPEAT_LIMITS == {
        A.RETRY_GRASP: 2, A.RESEAT: 2, A.REPLAN: 1, A.REGRASP: 1,
        A.STABILISE: 1, A.RETRY_CLAMP: 1, A.RETRY_DOOR: 1,
        A.WAIT_AND_REASSESS: 1, A.REOBSERVE: 1}
    assert ENTRY_RAISES_M == (0.05, 0.10)
    assert TERMINAL_SETTLE_S == 0.5


def test_controller_selection() -> None:
    assert controller("fixed") is None
    reactive_controller = controller("reactive")
    assert reactive_controller is not None
    assert isinstance(reactive_controller.coordinator.policy, ReactivePolicy)


def test_recovery_source_is_frozen() -> None:
    assert recovery_source_digest() == BASELINE_SOURCE_SHA256, (
        f"recovery code changed since baseline {BASELINE_VERSION}: re-run "
        "the paired benchmark and record a new baseline version")
