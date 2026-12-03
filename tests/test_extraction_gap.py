"""The F08 extraction-gap analysis."""

from cnc_tending.analysis.extraction_gap import extraction_gap, scenario_of


def record(controller: str, success: bool) -> dict:  # type: ignore[type-arg]
    reason = "" if success else ("exit_machine: unexpected contact "
                                 "fault_obstacle/workpiece (depth 0.0 mm)")
    events = [] if success else [{"stage": "extract", "variant": "escalate()",
                                  "rationale": "no further recovery for unknown"}]
    return {"key": f"set|{controller}|F08|high|billet|1", "spec": {
        "failure_id": "F08", "severity": "high", "part": "billet"},
        "success": success, "failed_stage": "" if success else "extract",
        "reason": reason, "recovery_events": events}


def test_tabulates_failures_and_options_at_the_failed_stage() -> None:
    assert scenario_of(record("reactive", True))[0] == "reactive"
    report = extraction_gap({"run": [record("reactive", False),
                                     record("structured-memory", False),
                                     record("reactive", True)]})
    run = report["per_run"]["run"]
    assert run["high|failed at extract"] == {"reactive": 1, "structured-memory": 1}
    assert run["high|contact"] == {"fault_obstacle/workpiece": 2}
    assert report["options_at_failed_stage"] == {"escalate()": 2}
    assert report["final_rationale"] == {"no further recovery for unknown": 2}
