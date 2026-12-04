from cnc_tending.phase8 import reproduce


def _record(**changes: object) -> dict:
    base = {"success": True, "failed_stage": "", "reason": "ok", "dropped": False,
            "cycle_time_s": 104.1, "recovery_attempts": 0, "exception": None,
            "terminal": {"category": "completed"}, "wall_time_s": 50.0,
            "decisions": [{"choice": "carry", "chosen": {"name": "brisk"}}],
            "recovery_events": []}
    base.update(changes)
    return base


def test_identical_records_ignore_wall_clock() -> None:
    assert reproduce.differences(_record(), _record(wall_time_s=61.0)) == []


def test_differences_name_the_field() -> None:
    found = reproduce.differences(
        _record(), _record(decisions=[{"choice": "carry",
                                       "chosen": {"name": "validated"}}]))
    assert len(found) == 1 and found[0].startswith("decisions")
    assert reproduce.differences(_record(), _record(cycle_time_s=104.2))
