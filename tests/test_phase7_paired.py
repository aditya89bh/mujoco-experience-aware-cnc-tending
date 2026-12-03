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


def decision(choice: str, name: str) -> dict[str, Any]:
    return {"choice": choice, "chosen": {"name": name}}


def change(choice: str, fallback: str, chosen: str) -> dict[str, Any]:
    return {"choice": choice, "fallback": fallback, "chosen": chosen,
            "changed": fallback != chosen, "reason": "more reliable: x"}


def scenario() -> list[dict[str, Any]]:
    c1, c2 = "A000|billet|5003|normal", "A001|billet|5004|normal"
    hybrid = rec("memory-hybrid-v3", c1, cycle_time_s=90.0,
                 decisions=[decision("grip", "centred"), decision("carry", "brisk"),
                            decision("insertion", "staged")],
                 memory=[change("grip", "centred", "centred"),
                         change("carry", "brisk", "brisk"),
                         change("insertion", "nominal", "staged")],
                 local={"insertion": {"success": True}})
    disabled = rec("memory-disabled-v3", c1, cycle_time_s=110.0,
                   decisions=[decision("grip", "centred"), decision("carry", "brisk"),
                              decision("insertion", "nominal")])
    tuned = rec("tuned-v3", c1, decisions=[decision("grip", "centred"),
                                           decision("carry", "brisk"),
                                           decision("insertion", "staged")],
                cycle_time_s=91.0, local={"insertion": {"success": True}})
    hybrid2 = rec("memory-hybrid-v3", c2, cycle_time_s=95.0,
                  decisions=[decision("carry", "brisk"),
                             decision("insertion", "staged"),
                             decision("carry", "validated")],
                  memory=[change("carry", "validated", "brisk"),
                          change("insertion", "nominal", "staged")])
    tuned2 = rec("tuned-v3", c2, decisions=[decision("carry", "validated"),
                                            decision("insertion", "staged")])
    return [hybrid, disabled, tuned, hybrid2, tuned2]


def test_changed_decisions() -> None:
    rows = p.changed_decisions(scenario(), "memory-hybrid-v3")
    assert len(rows) == 3
    first = rows[0]
    assert first["choice"] == "insertion" and first["vs memory-disabled-v3"] == "better"
    assert first["vs tuned-v3"] == "same" and first["tuned-v3 option"] == "staged"
    assert first["changes_in_episode"] == 1
    assert rows[1]["changes_in_episode"] == 2
    assert rows[1]["vs memory-disabled-v3"] == "missing"
    summary = p.summarise_changes(rows, "tuned-v3")
    assert summary["all changed decisions"] == {"better": 2, "same": 1}


def test_differing_decisions_use_the_first_decision() -> None:
    rows = p.differing_decisions(scenario(), "memory-hybrid-v3", "tuned-v3")
    assert [(r["configuration"][:4], r["choice"]) for r in rows] == [("A001", "carry")]
    assert rows[0]["memory-hybrid-v3"] == "brisk" and rows[0]["outcome"] == "better"


def test_grip_comparison() -> None:
    records = [rec("memory-hybrid-v3", decisions=[decision("grip", "centred")],
                   local={"grip": {"success": True}},
                   stages=[{"stage": "acquire_workpiece", "ok": True, "steps": []}]),
               rec("tuned-v3", decisions=[decision("grip", "yaw-aligned")],
                   local={"grip": {"success": False}}, recovery_attempts=1,
                   stages=[{"stage": "acquire_workpiece", "ok": False, "steps": []},
                           {"stage": "acquire_workpiece", "ok": True, "steps": []}])]
    found = p.grip_comparison(records)
    cell = found["cells"]["centred vs yaw-aligned"]
    assert cell["pairs"] == 1 and cell["memory-hybrid-v3 first_time"] == 1
    assert cell["tuned-v3 first_time"] == 0 and cell["outcomes"] == {"better": 1}
    assert cell["extra"]["tuned-v3 failed_grasps"] == 1.0
    assert found["outcomes_where_options_differ"] == {"better": 1}


def carry_decision(name: str, slip: float) -> dict[str, Any]:
    return {"choice": "carry", "chosen": {"name": name, "parameters": {
        "speed_m_s": {"brisk": 0.2, "validated": 0.1}[name]}},
        "context": {"lift_slip_m": slip}}


def test_carry_comparison_on_high_slip_billets() -> None:
    c2 = "A001|irregular|5004|normal"
    records = [rec("memory-hybrid-v3", decisions=[carry_decision("brisk", 0.0014)],
                   cycle_time_s=108.0, local={"carry": {"success": True}}),
               rec("tuned-v3", decisions=[carry_decision("validated", 0.0014)],
                   cycle_time_s=124.0, local={"carry": {"success": True}}),
               rec("memory-hybrid-v3", c2, decisions=[carry_decision("brisk", 0.0014)]),
               rec("tuned-v3", c2, decisions=[carry_decision("validated", 0.0014)])]
    found = p.carry_comparison(records)
    high = found["high_slip_billets"]["cells"]["brisk vs validated"]
    assert high["pairs"] == 1 and high["outcomes"] == {"better": 1}
    assert high["extra"]["memory-hybrid-v3 carry_speed_m_s"] == 0.2
    assert found["all"]["cells"]["brisk vs validated"]["pairs"] == 2
    assert p.lift_slip(rec("fixed")) is None


def test_insertion_comparison_per_workpiece() -> None:
    c2 = "A001|cylinder|5004|normal"
    records = [rec("memory-hybrid-v3", decisions=[decision("insertion", "staged")],
                   local={"insertion": {"success": True}}),
               rec("tuned-v3", decisions=[decision("insertion", "staged")],
                   local={"insertion": {"success": True}}),
               rec("memory-hybrid-v3", c2, decisions=[decision("insertion", "nominal")],
                   success=False, terminal={"category": "safe_stop"}),
               rec("tuned-v3", c2, decisions=[decision("insertion", "staged")],
                   success=False, terminal={"category": "safe_stop"},
                   recovery_attempts=2)]
    found = p.insertion_comparison(records)
    assert found["billet"]["cells"]["staged vs staged"]["outcomes"] == {"same": 1}
    cylinder = found["cylinder"]["cells"]["nominal vs staged"]
    assert cylinder["outcomes"] == {"better": 1}
    assert cylinder["extra"]["tuned-v3 recovery_attempts"] == 2.0
    assert found["all"]["pairs_with_different_options"] == 1


def test_abstentions() -> None:
    abstain = {"choice": "insertion", "fallback": "nominal", "chosen": "nominal",
               "changed": False,
               "reason": "no alternative with enough independent evidence",
               "evidence": {"nominal": {"configurations": 5, "support": 9},
                            "staged": {"configurations": 1, "support": 1}}}
    c2 = "A001|billet|5004|normal"
    records = [rec("memory-hybrid-v3", decisions=[decision("insertion", "nominal")],
                   memory=[abstain], recovery_attempts=2),
               rec("tuned-v3", decisions=[decision("insertion", "staged")]),
               rec("memory-hybrid-v3", c2, decisions=[decision("insertion", "nominal")],
                   memory=[{**abstain, "reason": "evidence does not favour another"}]),
               rec("tuned-v3", c2, decisions=[decision("insertion", "nominal")])]
    found = p.abstentions(records)
    assert found["decisions"] == 2
    assert found["by_choice"] == {
        "insertion abstained": {"possibly missed opportunity": 1},
        "insertion kept": {"same option as reference": 1}}
    assert found["rows"][0]["options_with_evidence"] == 1


def test_failure_evidence() -> None:
    def changed(config: str, ok_ref: bool, result_time: float) -> list[dict[str, Any]]:
        e = {"choice": "insertion", "fallback": "nominal", "chosen": "staged",
             "changed": True, "reason": "more reliable: bound 0.6 vs nominal 0.2",
             "evidence": {"nominal": {"success": 0.2, "configurations": 20},
                          "staged": {"success": 0.9, "configurations": 10}}}
        return [rec("memory-hybrid-v3", config, memory=[e], cycle_time_s=result_time,
                    decisions=[decision("insertion", "staged")]),
                rec("memory-disabled-v3", config, cycle_time_s=110.0,
                    decisions=[decision("insertion", "nominal")],
                    local={"insertion": {"success": ok_ref}})]
    records = (changed("A000|billet|5003|normal", False, 100.0)
               + changed("A001|billet|5004|normal", True, 120.0))
    found = p.failure_evidence(records)
    assert found["verdicts"] == {"avoided an ineffective action": 1,
                                 "premature abandonment": 1}
    assert found["rows"][0]["fallback stored_success"] == 0.2


def test_attribution_counts_episodes_not_decisions() -> None:
    found = p.attribution(scenario())
    assert found["changed_decisions"] == 3 and found["episodes_with_changes"] == 2
    assert found["single_change"] == {"insertion: nominal -> staged": {"same": 1}}
    assert found["several_changes"] == {"carry + insertion": {"better": 1}}
    assert found["episode_outcomes"] == {"better": 1, "same": 1}
