"""Parameter recommendations stay on the shared v2 grid."""

from test_memory_v2_evidence import HIGH, LOW, stats

from cnc_tending.memory.v2.parameters import in_range, parameter_of, profile, recommend

MID = "replan(mode=reroute,raise_m=0.075)"


def test_parameters_parsed_and_bounded() -> None:
    assert parameter_of(MID) == 0.075 and parameter_of("replan(mode=transport)") is None
    assert in_range(MID) and not in_range("replan(mode=reroute,raise_m=0.2)")


def test_recommendation_only_among_offered_in_range_values() -> None:
    far = "replan(mode=reroute,raise_m=0.2)"
    data = {LOW: stats(LOW, 3, 0), MID: stats(MID, 3, 3), far: stats(far, 9, 9)}
    verdict = recommend(data, [LOW, MID, HIGH, far], LOW)
    assert verdict.recommended == MID
    rows = profile(data, [LOW, MID, HIGH])
    assert [r["raise_m"] for r in rows] == [0.05, 0.075, 0.1]
    assert rows[2]["units"] == 0
