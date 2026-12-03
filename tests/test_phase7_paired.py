"""Items 36-44: paired analyses, on synthetic records."""

from __future__ import annotations

from typing import Any

import pytest

from cnc_tending.evaluation import paired as p


def rec(controller: str, configuration: str = "A000|billet|5003|normal",
        **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "controller": controller, "configuration": configuration, "group": "A",
        "part": configuration.split("|")[1], "failure_id": "", "severity": "",
        "exception": "", "success": True, "cycle_time_s": 100.0, "dropped": False,
        "terminal": {"category": "completed", "manufacturing_completed": True},
        "recovery_attempts": 0, "recovery_events": [], "decisions": [], "memory": [],
        "local": {}, "stages": []}
    base.update(extra)
    return base


def test_pairs_and_missing() -> None:
    records = [rec("memory-hybrid-v3"), rec("tuned-v3"),
               rec("memory-hybrid-v3", "A001|cylinder|5004|normal")]
    found, missing = p.pairs(records, "memory-hybrid-v3", "tuned-v3")
    assert [x.configuration for x in found] == ["A000|billet|5003|normal"]
    assert missing == ["A001|cylinder|5004|normal"]
    assert found[0].part == "billet" and found[0].exposure == "none"
    with pytest.raises(ValueError, match="two records"):
        p.by_configuration([rec("tuned-v3"), rec("tuned-v3")])


def test_exposure_of_a_failure_pair() -> None:
    def injected(controller: str, activated: float | None) -> dict[str, Any]:
        return rec(controller, "B000|billet|5500|F01-low", group="B",
                   failure_id="F01", severity="low",
                   injection={"injections": [{"activation_time_s": activated}]})
    found, _ = p.pairs([injected("memory-hybrid-v3", 3.0), injected("tuned-v3", None)],
                       "memory-hybrid-v3", "tuned-v3")
    assert found[0].exposure == "only_a" and found[0].failure == "F01"


def _one(a: dict[str, Any], b: dict[str, Any]) -> p.Pair:
    return p.Pair("c", a, b)


def test_outcome_ordering() -> None:
    base = rec("tuned-v3")
    cases = [
        (rec("m", dropped=True, terminal={"category": "unsafe_stop"}), "worse",
         "safety"),
        (rec("m", success=False, terminal={"category": "safe_stop"}), "worse",
         "completion"),
        (rec("m", cycle_time_s=95.0), "better", "time"),
        (rec("m", cycle_time_s=98.5), "same", "same"),
        (rec("m", recovery_attempts=2), "worse", "retries"),
        (rec("m", success=False, exception="E", cycle_time_s=None), "worse",
         "completion")]
    for a, expected, criterion in cases:
        assert p.outcome(_one(a, base)) == expected
        assert p.decided_by(a, base) == criterion
    # safety outranks completion
    unsafe_done = rec("m", dropped=True)
    assert p.outcome(_one(unsafe_done, rec("t", success=False))) == "worse"


def test_classify_counts_and_criteria() -> None:
    records = [rec("memory-hybrid-v3", cycle_time_s=90.0), rec("tuned-v3"),
               rec("memory-hybrid-v3", "A001|billet|5004|normal", recovery_attempts=1),
               rec("tuned-v3", "A001|billet|5004|normal"),
               rec("memory-hybrid-v3", "A002|billet|5005|normal"),
               rec("tuned-v3", "A002|billet|5005|normal")]
    found = p.compare(records, "memory-hybrid-v3", "tuned-v3")
    assert (found["better"], found["same"], found["worse"]) == (1, 1, 1)
    assert found["decided_by"] == {"better: time": 1, "worse: retries": 1}
    assert [r["outcome"] for r in found["rows"]] == ["better", "worse", "same"]
