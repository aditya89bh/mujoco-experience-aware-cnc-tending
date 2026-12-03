"""Phase 7 measures (items 26-35), on synthetic episode records."""

from __future__ import annotations

from typing import Any

import pytest

from cnc_tending.evaluation import metrics as m


def stage(name: str, ok: bool, start: float, end: float, reason: str = "ok",
          **steps: Any) -> dict[str, Any]:
    return {"stage": name, "ok": ok, "reason": reason, "start_s": start, "end_s": end,
            "steps": [{"name": k, "ok": True, **v} for k, v in steps.items()]}


def record(**extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "controller": "tuned-v3", "configuration": "A000|billet|5003|normal",
        "group": "A", "part": "billet", "failure_id": "", "exception": "",
        "success": True, "failed_stage": "", "cycle_time_s": 100.0,
        "dropped": False, "terminal": {"manufacturing_completed": True,
                                       "category": "completed"},
        "unintended_contacts": [], "interlock_rejections": [],
        "recovery_attempts": 0, "recovery_events": [], "stages": [],
        "decisions": [], "memory": [], "selector_calls_s": [], "wall_time_s": 20.0,
        "local": {}, "seating_error_m": 0.0005, "max_in_hand_motion_m": 0.001}
    base.update(extra)
    return base


def test_completion() -> None:
    done = m.completion_metrics(record())
    assert done["completed"] and done["failed_stage"] == ""
    failed = m.completion_metrics(record(success=False, failed_stage="clamp",
                                         terminal={"manufacturing_completed": False}))
    assert not failed["completed"] and failed["failed_stage"] == "clamp"
    assert not failed["verification_disagrees"]
    crashed = m.completion_metrics(record(success=False, exception="ValueError: x"))
    assert crashed["failed_stage"] == "exception" and crashed["exception"]
    odd = m.completion_metrics(record(terminal={"manufacturing_completed": False}))
    assert odd["completed"] and odd["verification_disagrees"]


def test_summarise_counts_and_means() -> None:
    rows = m.summarise([record(), record(success=False, failed_stage="clamp",
                                         terminal={})], m.completion_metrics)
    assert rows["tuned-v3"]["episodes"] == 2
    assert rows["tuned-v3"]["completed"] == 1
    assert rows["tuned-v3"]["failed_stage"] == {"clamp": 1}
    assert rows["tuned-v3"]["completed_rate"] == pytest.approx(0.5)


def test_time_split_and_per_part() -> None:
    rows = [record(cycle_time_s=100.0), record(cycle_time_s=110.0),
            record(success=False, cycle_time_s=40.0),
            record(success=False, exception="E", cycle_time_s=None)]
    assert m.time_metrics(rows[2]) == {"cycle_time_s": 40.0,
                                       "completed_cycle_time_s": None,
                                       "unsuccessful_time_s": 40.0}
    per = m.time_per_completed_part(rows)["tuned-v3"]
    assert per["total_time_s"] == 250.0 and per["completed"] == 2
    assert per["time_per_completed_part_s"] == 125.0
    assert per["unsuccessful_time_s"] == 40.0
    assert m.time_metrics(record(cycle_time_s=float("nan")))["cycle_time_s"] is None
