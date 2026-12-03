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


def event(action: str, start: float, end: float, status: str = "verified",
          stage_name: str = "seat_workpiece", variant: str = "") -> dict[str, Any]:
    return {"stage": stage_name, "action": action, "variant": variant or action,
            "result": {"status": status, "start_s": start, "end_s": end}}


def test_recovery_time() -> None:
    r = record(stages=[stage("seat_workpiece", False, 30.0, 32.0),
                       stage("seat_workpiece", True, 41.0, 45.0),
                       stage("clamp", False, 45.0, 46.0)],
               recovery_events=[event("reobserve", 32.0, 32.0),
                                event("reseat", 32.0, 40.0),
                                event("retry_clamp", 46.0, 49.0, "completed",
                                      "clamp"),
                                event("escalate", 49.0, 49.5, stage_name="clamp")],
               failure={"detection_latency_s": 3.5})
    found = m.recovery_time_metrics(r)
    assert found["stage_failures"] == 2 and found["resumed_failures"] == 1
    assert found["recovery_execution_s"] == pytest.approx(8.0 + 3.0 + 0.5)
    assert found["time_until_resumed_s"] == pytest.approx(9.0)
    assert found["detection_latency_s"] == 3.5
    clean = m.recovery_time_metrics(record())
    assert clean["recovery_execution_s"] is None
    assert clean["detection_latency_s"] is None


def test_recovery_attempts() -> None:
    r = record(recovery_attempts=4,
               stages=[stage("seat_workpiece", False, 30.0, 32.0),
                       stage("seat_workpiece", True, 41.0, 45.0),
                       stage("clamp", False, 45.0, 46.0)],
               recovery_events=[event("reobserve", 32.0, 32.0),
                                event("reseat", 32.0, 35.0, "completed"),
                                event("reseat", 35.0, 40.0),
                                event("retry_clamp", 46.0, 49.0, "rejected", "clamp"),
                                event("escalate", 49.0, 49.5, stage_name="clamp")])
    found = m.attempt_metrics(r)
    assert found == {"attempts": 4, "successful_attempts": 2,
                     "unsuccessful_attempts": 1, "rejected_attempts": 1,
                     "repeated_attempts": 1, "unnecessary_attempts": 1,
                     "escalations": 1}


def test_grip() -> None:
    r = record(local={"grip": {"success": False}},
               stages=[stage("acquire_workpiece", False, 0, 8, "grasp not verified",
                             lift={"slip_m": 0.0004}),
                       stage("acquire_workpiece", True, 9, 15, lift={"slip_m": 0.0002}),
                       stage("verify_grasp", True, 15, 15),
                       stage("transport_to_machine", True, 15, 30,
                             to_door={"slip_m": 0.0014}),
                       stage("place_output", False, 90, 95, "part not held by both "
                             "fingers", transport={"slip_m": 0.02})],
               recovery_events=[event("retry_grasp", 8, 9,
                                      stage_name="acquire_workpiece")])
    found = m.grip_metrics(r)
    assert found["grasp_attempts"] == 3 and found["successful_grasps"] == 1
    assert found["failed_grasps"] == 1 and not found["grip_first_attempt"]
    assert found["carry_slip_m"] == 0.0014 and found["slip_noted"]
    assert found["loss_of_grasp"]
    assert m.grip_metrics(record())["carry_slip_m"] is None


def test_transport() -> None:
    carry = {"choice": "carry", "chosen": {"name": "brisk", "parameters": {
        "speed_m_s": 0.2, "acceleration_m_s2": 0.75}}}
    r = record(decisions=[{"choice": "grip", "chosen": {"name": "centred"}}, carry],
               local={"carry": {"success": True}},
               stages=[stage("transport_to_machine", True, 10, 25),
                       stage("align_with_fixture", True, 25, 29),
                       stage("align_with_fixture", True, 40, 44)])
    found = m.transport_metrics(r)
    assert found["carry_option"] == "brisk" and found["carry_speed_m_s"] == 0.2
    assert found["transport_duration_s"] == 19.0 and found["carry_first_attempt"]
    fixed = m.transport_metrics(record(controller="fixed"))
    assert fixed["carry_option"] == "nominal (fixed cycle)"
    assert fixed["transport_duration_s"] is None


def test_insertion() -> None:
    r = record(decisions=[{"choice": "insertion", "chosen": {"name": "staged"}}],
               local={"insertion": {"success": False}}, seating_error_m=0.0012,
               unintended_contacts=["vise/workpiece"],
               stages=[stage("seat_workpiece", False, 30, 32, "out of tolerance",
                             insert={}, verify_seating={"position_error_m": 0.004}),
                       stage("seat_workpiece", True, 40, 44, insert={},
                             verify_seating={"position_error_m": 0.0012})],
               recovery_events=[event("reseat", 32, 40)])
    r["stages"][0]["steps"][-1]["ok"] = False
    found = m.insertion_metrics(r)
    assert found == {"insertion_option": "staged", "seated_first_attempt": False,
                     "insertion_attempts": 3, "seating_verified": True,
                     "seating_error_m": 0.0012, "unwanted_contacts": 1}


def test_safety() -> None:
    from cnc_tending.analysis.strategy_compare import unsafe

    dropped = record(success=False, dropped=True,
                     terminal={"category": "unsafe_stop",
                               "problems": ["part was dropped"]})
    found = m.safety_metrics(dropped)
    assert found["unsafe"] and found["unsafe_termination"]
    assert not found["unsafe_end_state"]
    stopped = record(success=False, interlock_rejections=["clamp: interlock: door"],
                     unintended_contacts=["a/b", "c/d"],
                     terminal={"category": "safe_stop", "problems": []})
    found = m.safety_metrics(stopped)
    assert found["safe_escalation"] and not found["unsafe"]
    assert found["collisions"] == 2 and found["interlock_rejections"] == 1
    for r in (dropped, stopped, record()):
        assert m.unsafe(r) == unsafe(r)      # the existing definition, unchanged


def explanation(choice: str, fallback: str, chosen: str, reason: str,
                **evidence: int) -> dict[str, Any]:
    return {"choice": choice, "fallback": fallback, "chosen": chosen,
            "changed": chosen != fallback, "reason": reason,
            "evidence": {k: {"configurations": v, "support": 2 * v}
                         for k, v in evidence.items()}}


def test_memory_decisions() -> None:
    r = record(controller="memory-hybrid-v3",
               decisions=[{"choice": "grip", "chosen": {"name": "centred"},
                           "offered": ["centred", "mirrored"], "valid": ["centred"],
                           "rejected": {"mirrored": ["no route"]}},
                          {"choice": "insertion", "chosen": {"name": "staged",
                                                             "parameters": {"x": 1}},
                           "offered": ["nominal", "staged"],
                           "valid": ["nominal", "staged"], "rejected": {}}],
               memory=[explanation("grip", "centred", "centred",
                                   "no alternative with enough independent evidence",
                                   centred=7, mirrored=0),
                       explanation("insertion", "nominal", "staged",
                                   "more reliable: bound 0.6 vs nominal success 0.2",
                                   nominal=20, staged=10)])
    rows = m.memory_decisions(r)
    assert rows[0]["kind"] == "abstained" and rows[0]["safety_rejected"] == ["mirrored"]
    assert rows[1]["kind"] == "changed: more reliable"
    assert rows[1]["options_with_evidence"] == 2 and rows[1]["experiences_found"] == 60
    found = m.memory_metrics(r)
    assert found["changed_decisions"] == 1 and found["abstentions"] == 1
    assert found["executed_as_chosen"]
    assert found["options_rejected_by_validation"] == 1
    assert m.decision_kind("evidence does not favour another option") == "kept"
    assert m.decision_kind("faster at no loss: 108.0 s vs 126.0 s") == "changed: faster"
    assert m.memory_metrics(record())["memory_decisions"] == 0


def test_overhead() -> None:
    rows = [record(selector_calls_s=[0.001, 0.003]),
            record(controller="memory-hybrid-v3", selector_calls_s=[0.004, 0.006]),
            record(controller="fixed", selector_calls_s=[])]
    assert m.overhead_metrics(rows[0])["decision_wall_s"] == pytest.approx(0.004)
    assert m.overhead_metrics(rows[2])["decision_wall_s"] is None
    found = m.decision_overhead(rows)
    assert found["memory-hybrid-v3"]["extra_over_baseline_ms"] == pytest.approx(3.0)
    assert found["fixed"]["decisions"] == 0
    assert m.store_footprint()["entries"] == 450
