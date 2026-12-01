"""Classification, candidates and the reactive policy."""

from dataclasses import replace

import pytest
from failure_helpers import cell

from cnc_tending.failures.symptoms import Symptom
from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.candidates import candidates
from cnc_tending.recovery.classification import Condition, classify
from cnc_tending.recovery.context import (
    EpisodeHistory,
    HistoryEntry,
    RecoveryContext,
    build_context,
)
from cnc_tending.recovery.reactive import ReactivePolicy, variant
from cnc_tending.recovery.safety import PartControl, safety_context


@pytest.fixture(scope="module")
def idle() -> tuple[RecoveryContext, object]:
    c = cell()
    return (build_context(c, "x", "", (), EpisodeHistory(), 5, 60.0),
            safety_context(c))


def _case(idle: tuple[RecoveryContext, object], stage: str, reason: str,
          kinds: tuple[K, ...], **safety: object) -> Condition:
    context, base = idle
    symptoms = tuple(Symptom(k, 1.0, stage, reason) for k in kinds)
    return classify(replace(context, stage=stage, failure_reason=reason,
                            symptoms=symptoms),
                    replace(base, **safety))  # type: ignore[type-var]


def test_conditions_follow_observations_not_failure_identifiers(
        idle: tuple[RecoveryContext, object]) -> None:
    held = {"part_control": PartControl.HELD}
    assert _case(idle, "acquire_workpiece", "close_and_verify: finger width",
                 (K.FINGER_SEPARATION_INVALID,)) is Condition.FAILED_ACQUISITION
    assert _case(idle, "transport_to_machine", "to_door: slipped",
                 (K.IN_HAND_SLIP,)) is Condition.UNSTABLE_GRASP
    assert _case(idle, "align_with_fixture", "unexpected contact",
                 (K.UNEXPECTED_CONTACT,), **held) is Condition.BLOCKED_MOTION
    assert _case(idle, "seat_workpiece", "part yawed 3.8 deg",
                 (K.ORIENTATION_ERROR,)) is Condition.INVALID_SEATING
    assert _case(idle, "clamp", "jaw forces below", (K.CLAMP_FORCE_LOW,)) is \
        Condition.INSUFFICIENT_CLAMP
    assert _case(idle, "prepare_machine", "machine fault: door did not reach",
                 (K.DOOR_OBSTRUCTED, K.MACHINE_FAULT)) is Condition.DOOR_OBSTRUCTION
    assert _case(idle, "prepare_machine", "interlock: machine not ready",
                 (K.MACHINE_REJECTED,)) is Condition.MACHINE_UNAVAILABLE
    assert _case(idle, "machining", "machine fault: machining held longer",
                 (K.MACHINE_FAULT,)) is Condition.INTERRUPTED_MACHINING
    assert _case(idle, "transport_to_machine", "slipped", (K.IN_HAND_SLIP,),
                 part_control=PartControl.LOOSE) is Condition.PART_LOST


def test_every_condition_has_candidates_ending_in_escalation(
        idle: tuple[RecoveryContext, object]) -> None:
    context, safety = idle
    for condition in Condition:
        found = candidates(condition, context, safety)  # type: ignore[arg-type]
        assert found and found[-1].action is A.ESCALATE
    lost = candidates(Condition.PART_LOST, context, safety)  # type: ignore[arg-type]
    assert [p.action for p in lost] == [A.ESCALATE]
    blocked = candidates(Condition.BLOCKED_MOTION, context, safety)  # type: ignore[arg-type]
    assert [p.parameters.get("raise_m") for p in blocked[:2]] == [0.05, 0.10]


def test_the_reactive_policy_orders_limits_and_escalates(
        idle: tuple[RecoveryContext, object]) -> None:
    context, safety = idle
    policy = ReactivePolicy()
    on_tray = replace(context, stage="acquire_workpiece", failure_reason="x",
                      safety=safety)  # type: ignore[arg-type]
    assert [p.action for p in policy.propose(on_tray)] == [A.RETRY_GRASP, A.ESCALATE]
    key = variant(policy.propose(on_tray)[0])
    failed_twice = replace(on_tray, history=tuple(
        HistoryEntry(A.RETRY_GRASP, "acquire_workpiece", False, "x", key)
        for _ in range(2)))
    assert [p.action for p in policy.propose(failed_twice)] == [A.ESCALATE]
    lost = replace(on_tray, safety=replace(safety, part_control=PartControl.LOOSE))  # type: ignore[type-var]
    assert [p.action for p in policy.propose(lost)] == [A.ESCALATE]


def test_an_unstable_grasp_is_stabilised_first_then_replanned_or_regrasped(
        idle: tuple[RecoveryContext, object]) -> None:
    context, safety = idle
    policy = ReactivePolicy()
    slip = (Symptom(K.IN_HAND_SLIP, 1.0, "transport_to_machine", "slipped"),)
    base = replace(context, stage="transport_to_machine", failure_reason="slipped",
                   symptoms=slip, safety=replace(  # type: ignore[type-var]
                       safety, part_control=PartControl.HELD))
    assert policy.propose(base)[0].action is A.STABILISE
    after = replace(base, history=(HistoryEntry(A.STABILISE, "transport_to_machine",
                                                True, "held"),))
    assert policy.propose(after)[0].action is A.REPLAN
    dropped = replace(after, safety=replace(  # type: ignore[type-var]
        safety, part_control=PartControl.SUPPORTED))
    assert policy.propose(dropped)[0].action is A.REGRASP
