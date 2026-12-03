"""Shared extraction re-planning (recovery/v2)."""

import pytest
from memory_helpers import context

from cnc_tending.recovery.classification import Condition, classify
from cnc_tending.recovery.context import HistoryEntry
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.reactive import ReactivePolicy, variant
from cnc_tending.recovery.safety import PartControl
from cnc_tending.recovery.v2.coordinator import RecoveryCoordinatorV2
from cnc_tending.recovery.v2.extraction import classify_v2
from cnc_tending.recovery.v2.reactive import ReactivePolicyV2
from cnc_tending.tending.cycle import RESUME_CHECKPOINTS

EXIT = "exit_machine: unexpected contact fault_obstacle/workpiece"


def test_blocked_extraction_is_classified_only_by_v2() -> None:
    blocked = context("extract", reason=EXIT, machine_state="unclamped")
    assert blocked.safety is not None
    assert classify(blocked, blocked.safety) is Condition.UNKNOWN          # v1
    assert classify_v2(blocked, blocked.safety) is Condition.BLOCKED_MOTION
    dropped = context("extract", reason=EXIT, part_control=PartControl.SUPPORTED)
    assert dropped.safety is not None
    assert classify_v2(dropped, dropped.safety) is Condition.UNKNOWN


def test_reactive_v2_offers_raised_exits_and_v1_does_not() -> None:
    blocked = context("extract", reason=EXIT)
    v2 = [variant(p) for p in ReactivePolicyV2().propose(blocked)]
    assert v2 == ["replan(mode=exit,raise_m=0.05)", "replan(mode=exit,raise_m=0.075)",
                  "replan(mode=exit,raise_m=0.1)", "escalate()"]
    assert [variant(p) for p in ReactivePolicy().propose(blocked)] == ["escalate()"]
    tried = context("extract", reason=EXIT)
    history = (HistoryEntry(v2_first := ReactivePolicyV2().propose(blocked)[0].action,
                            "extract", False, "contact",
                            "replan(mode=exit,raise_m=0.05)"),)
    from dataclasses import replace
    again = [variant(p) for p in ReactivePolicyV2().propose(replace(tried,
                                                                    history=history))]
    assert again[0] == "replan(mode=exit,raise_m=0.075)" and v2_first


def test_reactive_v2_keeps_v1_rules_elsewhere() -> None:
    entry = context("align_with_fixture")
    v2 = [variant(p) for p in ReactivePolicyV2().propose(entry)]
    assert "replan(mode=reroute,raise_m=0.075)" in v2
    assert v2[-1] == "escalate()"


def test_registry_and_checkpoint() -> None:
    handler = controller("reactive-v2")
    assert handler is not None
    assert isinstance(handler.coordinator, RecoveryCoordinatorV2)
    assert handler.coordinator.policy.name == "reactive-v2"
    assert not isinstance(controller("reactive").coordinator,  # type: ignore[union-attr]
                          RecoveryCoordinatorV2)
    assert RESUME_CHECKPOINTS["extract"] == frozenset({"place_output"})
    with pytest.raises(ValueError):
        controller("structured-memory-v2")


def test_v2_dispatch_routes_grasp_retries_and_exits() -> None:
    import inspect

    from cnc_tending.recovery.v2 import coordinator, grasp

    source = inspect.getsource(coordinator.execute_v2)
    assert "retry_grasp_v2" in source and "reroute_exit" in source
    check = inspect.getsource(grasp.check_v2)
    assert "NEAR_PART_PAIRS" in check            # grasp pose: nominal allowance
    assert '("approach", above, free)' in check  # approach: full clearance
    retry = inspect.getsource(grasp.retry_grasp_v2)
    assert "robot.close_and_verify" in retry and "verify_grasp_hold" in retry
