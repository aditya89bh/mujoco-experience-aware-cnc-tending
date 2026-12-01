"""Recovery context: controller-visible facts only."""

from dataclasses import fields

from failure_helpers import cell

from cnc_tending.failures.symptoms import Symptom, SymptomKind
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.context import (
    EpisodeHistory,
    HistoryEntry,
    RecoveryContext,
    build_context,
)


def test_context_reflects_the_observed_cell_and_episode_history() -> None:
    c = cell()
    history = EpisodeHistory()
    history.record(HistoryEntry(RecoveryAction.RETRY_GRASP, "acquire_workpiece",
                                False, "finger width"))
    symptom = Symptom(SymptomKind.FINGER_SEPARATION_INVALID, 5.0,
                      "acquire_workpiece/close_and_verify", "finger width")
    context = build_context(c, "acquire_workpiece", "finger width", (symptom,),
                            history, attempts_left=4, time_left_s=60.0)
    assert context.symptom_kinds == {SymptomKind.FINGER_SEPARATION_INVALID}
    assert not context.holding and not context.touching_part
    assert context.part_on("input_tray") and context.machine_state == "idle"
    assert context.attempts(RecoveryAction.RETRY_GRASP) == 1
    assert context.attempts(RecoveryAction.RETRY_GRASP, "clamp") == 0
    history.record(HistoryEntry(RecoveryAction.REOBSERVE, "acquire_workpiece", True))
    assert len(context.history) == 1  # a snapshot, not a live view


def test_context_has_no_field_for_hidden_failure_information() -> None:
    names = {f.name for f in fields(RecoveryContext)}
    for word in ("failure_id", "scenario", "severity", "cause", "inject",
                 "activation", "ground"):
        assert not any(word in name for name in names), word
