"""Decision-opportunity classification."""

import json
from pathlib import Path

from cnc_tending.analysis.opportunity import classify, opportunities


def record(offered: list[str], refused: list[str]) -> dict[str, object]:
    return {"key": "k", "spec": {"part": "billet"},
            "traces": [{"stage": "s", "condition": "c", "offered": offered,
                        "refused": [[v, ["no"]] for v in refused]}]}


def test_classification() -> None:
    assert classify(["escalate()"], set()) == "mandatory_stop"
    assert classify(["retry_clamp()", "escalate()"], {"retry_clamp()"}) == (
        "mandatory_stop")
    assert classify(["retry_grasp()", "escalate()"], set()) == "single_option"
    assert classify(["a()", "b()", "escalate()"], set()) == "genuine_choice"


def test_plausibility_needs_distinguishing_evidence() -> None:
    offered = ["a()", "b()", "escalate()"]
    none = opportunities([record(offered, [])], {"per_situation": {}})
    assert none["kinds"] == {"genuine_choice": 1} and none["plausible_decisions"] == 0
    cov = {"per_situation": {"s|c|billet": {"variants": {
        "b()": {"configurations": 2, "failure_configurations": 0}}}}}
    assert opportunities([record(offered, [])], cov)["plausible_decisions"] == 1
    hopeless = {"per_situation": {"s|c|billet": {"variants": {"a()": {
        "failure_configurations": 3, "success_configurations": 0}}}}}
    single = opportunities([record(["a()", "escalate()"], [])], hopeless)
    assert single["plausible_decisions"] == 1


def test_committed_report() -> None:
    report = json.loads(Path("docs/data/phase6b_opportunities.json").read_text())
    assert sum(report["kinds"].values()) == report["decisions"] == 56
