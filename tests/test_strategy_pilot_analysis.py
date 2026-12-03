"""Pilot analysis (item 35): paired outcomes and memory-changed decisions."""

from typing import Any

from cnc_tending.analysis.strategy_pilot import (
    changed_decisions,
    compare_outcomes,
    decision_counts,
    paired,
    summary,
)


def episode(option: str, configuration: str = "billet|6616", success: bool = True,
            time_s: float = 120.0, attempts: int = 0, dropped: bool = False,
            memory: list[dict[str, Any]] | None = None,
            local: bool = True) -> dict[str, Any]:
    return {"option": option, "configuration": configuration, "success": success,
            "cycle_time_s": time_s, "recovery_attempts": attempts,
            "dropped": dropped, "terminal": {"category": "completed"},
            "local": {"carry": {"success": local}}, "memory": memory or []}


def test_outcome_order_safety_completion_time_then_retries() -> None:
    ref = episode("memory-disabled-v3")
    assert compare_outcomes(episode("a", dropped=True), ref) == "worse"
    assert compare_outcomes(episode("a"), episode("r", success=False)) == "better"
    assert compare_outcomes(episode("a", time_s=110.0), ref) == "better"
    assert compare_outcomes(episode("a", time_s=121.5), ref) == "same"
    assert compare_outcomes(episode("a", attempts=0),
                            episode("r", attempts=2)) == "better: fewer retries only"
    assert compare_outcomes(episode("a", attempts=1), ref) == "worse: more retries only"


def test_changed_decision_is_paired_with_the_reference() -> None:
    change = {"choice": "carry", "fallback": "brisk", "chosen": "fast",
              "changed": True, "reason": "faster at no loss: 100.0 s vs 110.0 s",
              "evidence": {"fast": {"configurations": 4, "success": 1.0},
                           "brisk": {"configurations": 5, "success": 1.0},
                           "validated": {"configurations": 3}}}
    keep = {"choice": "insertion", "fallback": "nominal", "chosen": "nominal",
            "changed": False, "reason": "no alternative with enough independent "
            "evidence", "evidence": {}}
    records = [episode("memory-disabled-v3", time_s=120.0),
               episode("memory-hybrid-v3", time_s=111.0, memory=[change, keep]),
               episode("tuned-v3", time_s=119.0)]
    rows = changed_decisions(records)
    assert len(rows) == 1
    assert rows[0]["outcome"] == "better" and rows[0]["chosen"] == "fast"
    assert set(rows[0]["evidence"]) == {"fast", "brisk"}
    counts = decision_counts(records)["memory-hybrid-v3"]
    assert counts["decisions"] == 2 and counts["changed"] == 1
    assert paired(records) == {"memory-hybrid-v3": {"better": 1},
                               "tuned-v3": {"same": 1}}
    assert summary(records)["tuned-v3"]["completed"] == 1
