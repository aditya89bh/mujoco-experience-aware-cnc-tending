"""Evidence-aware ranking (ranking/2)."""

from cnc_tending.memory.v2.aggregation import ActionStats
from cnc_tending.memory.v2.evidence import rank, wilson

LOW, HIGH, TRANSPORT = ("replan(mode=reroute,raise_m=0.05)",
                        "replan(mode=reroute,raise_m=0.1)", "replan(mode=transport)")


def stats(variant: str, units: int, successes: int, unsafe: int = 0) -> ActionStats:
    n = float(units)
    return ActionStats(variant, "replan", units, units, n, float(successes),
                       n - successes, successes / n, successes / n, successes / n,
                       0.0, unsafe / n, unsafe, successes, units - successes, 5.0)


def test_wilson_is_conservative_for_thin_evidence() -> None:
    thin, thick = wilson(1, 1), wilson(10, 10)
    assert thin[0] < thick[0] < 1.0 and thin[1] == 1.0
    assert wilson(0, 0) == (0.0, 1.0)


def test_alternative_needs_support_and_a_margin() -> None:
    offered = [LOW, HIGH]
    strong = {LOW: stats(LOW, 4, 0), HIGH: stats(HIGH, 4, 4)}
    assert rank(strong, offered, LOW).recommended == HIGH
    thin = {LOW: stats(LOW, 4, 0), HIGH: stats(HIGH, 1, 1)}
    verdict = rank(thin, offered, LOW)
    assert verdict.recommended is None and verdict.discouraged == {LOW}
    assert verdict.reason == "insufficient independent evidence"
    agree = {LOW: stats(LOW, 4, 4), HIGH: stats(HIGH, 4, 3)}
    agreed = rank(agree, offered, LOW)
    assert agreed.reason == "evidence agrees with the reactive default"


def test_unsafe_evidence_is_never_recommended() -> None:
    risky = {LOW: stats(LOW, 3, 0), TRANSPORT: stats(TRANSPORT, 4, 4, unsafe=1)}
    assert rank(risky, [LOW, TRANSPORT], LOW).recommended is None


def test_consistent_failures_are_discouraged_not_removed() -> None:
    offered = [LOW, HIGH, TRANSPORT]
    data = {LOW: stats(LOW, 2, 0), HIGH: stats(HIGH, 1, 0),
            TRANSPORT: stats(TRANSPORT, 3, 3)}
    verdict = rank(data, offered, LOW)
    assert verdict.discouraged == {LOW}          # HIGH: one unit is not enough
    assert not verdict.escalate_first
    assert verdict.recommended == TRANSPORT


def test_escalate_first_needs_strong_negative_evidence_for_every_option() -> None:
    offered = [LOW, HIGH]
    hopeless = {LOW: stats(LOW, 3, 0), HIGH: stats(HIGH, 3, 0)}
    assert rank(hopeless, offered, LOW).escalate_first
    thin = {LOW: stats(LOW, 3, 0), HIGH: stats(HIGH, 2, 0)}
    assert not rank(thin, offered, LOW).escalate_first
    unknown = {LOW: stats(LOW, 3, 0)}
    assert not rank(unknown, offered, LOW).escalate_first


def test_retry_view_prefers_same_retry_position() -> None:
    from dataclasses import replace

    from test_memory_retrieval import REROUTE, stored

    from cnc_tending.memory.identity import ExperienceIdentity
    from cnc_tending.memory.v2.aggregation import Neighbour
    from cnc_tending.memory.v2.evidence import retry_view

    def at(index: int) -> Neighbour:
        e = stored(REROUTE)
        return Neighbour(replace(e, identity=ExperienceIdentity.create(
            "ep", index, "r", "c", 1.0 + index)), 1.0)
    first, retry = at(0), at(1)
    assert retry_view([first, retry], True) == [retry]
    assert retry_view([first, retry], False) == [first]
    assert retry_view([first], True) == [first]
