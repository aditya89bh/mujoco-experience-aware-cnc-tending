from cnc_tending.phase8 import rules


def test_rules_are_enforced_by_frozen_code() -> None:
    found = rules.check()
    assert found["ok"]
    budget = found["values"]["recovery_budget"]
    assert budget["total_attempts"] == 8 and budget["stage_attempts"] == 5
    assert found["values"]["max_stage_recoveries"] == 2
