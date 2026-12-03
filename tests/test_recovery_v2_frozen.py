"""reactive-v2 is frozen before the Phase 6B pilot (item 27).

reactive-v2 is the reactive baseline every v2 memory controller is
compared with, and its shared capabilities (v2 re-entry grid, extraction
re-planning, grasp-retry check, v2 coordinator) are exactly those the v2
memory controllers use. These tests fail if any of it changes, so the
pilot comparison cannot silently drift. The v1 baseline stays frozen by
test_recovery_baseline_frozen. If v2 must change, version it as
reactive-v3 and re-run the pilot.
"""

import hashlib
from pathlib import Path

from cnc_tending.recovery import v2
from cnc_tending.recovery.budgets import RecoveryBudget
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.reactive import REPEAT_LIMITS
from cnc_tending.recovery.v2.coordinator import RecoveryCoordinatorV2
from cnc_tending.recovery.v2.parameters import RAISE_M_V2
from cnc_tending.recovery.v2.reactive import ReactivePolicyV2
from cnc_tending.tending.cycle import RESUME_CHECKPOINTS

BASELINE_VERSION = "reactive-v2"
V2_SOURCE_SHA256 = "08f1975febd78e93bd563d6cae03681205bd043335a7396b1f2f3e8974539011"


def v2_source_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(v2.__file__).parent.glob("*.py")):
        if path.name == "__init__.py":
            continue
        digest.update(path.name.encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def test_v2_source_is_frozen() -> None:
    assert v2_source_digest() == V2_SOURCE_SHA256


def test_v2_configuration_is_the_frozen_one() -> None:
    handler = controller("reactive-v2")
    assert handler is not None
    assert isinstance(handler.coordinator, RecoveryCoordinatorV2)
    assert handler.coordinator.policy.version == BASELINE_VERSION
    assert isinstance(handler.coordinator.policy, ReactivePolicyV2)
    # Fairness: same budget and repeat limits as reactive-v1.
    assert handler.coordinator.budget == RecoveryBudget()
    assert sum(REPEAT_LIMITS.values()) == 11       # the v1 limits, unchanged
    assert RAISE_M_V2 == (0.05, 0.075, 0.10)
    assert RESUME_CHECKPOINTS["extract"] == frozenset({"place_output"})
