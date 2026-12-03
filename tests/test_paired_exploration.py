"""Paired alternative-action episodes on a 6B development seed."""

from cnc_tending.analysis.paired_exploration import run_planned, verify_pairs
from cnc_tending.memory.v2.schedule import Planned

LOW, HIGH = "replan(mode=reroute,raise_m=0.05)", "replan(mode=reroute,raise_m=0.1)"


def test_branches_share_the_pre_decision_state() -> None:
    records = [run_planned(Planned("F08", "high", "billet", 3001, choice), "dev-test")
               for choice in (LOW, HIGH)]
    check = verify_pairs(records)
    assert check == {"configurations": 1, "verified_pairs": 1, "deviations": []}
    executed = [[e["variant"] for e in r["recovery_events"] if e["result"]][0]
                for r in records]
    assert executed == [LOW, HIGH]                     # the forced options ran
    for record in records:
        assert record["recording_errors"] == []
        tags = record["entries"][0]["tags"]
        assert "partition:development" in tags and "phase:6b" in tags


def test_deviations_are_reported() -> None:
    def branch(state: str, at: float) -> dict[str, object]:
        return {"configuration": "c", "decision_state": state, "choice_offered": True,
                "injection": {"activation_time_s": at}}

    assert verify_pairs([branch("a", 1.0), branch("b", 1.0)])["deviations"][0][
        "issue"] == "different pre-decision state"
    assert verify_pairs([branch("a", 1.0), branch("a", 2.0)])["deviations"][0][
        "issue"] == "different disturbance exposure"
