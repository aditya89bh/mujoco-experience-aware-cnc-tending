"""Outdated strategy experience is set aside (Phase 6C item 27)."""

from v3_helpers import CONTEXT, experience, option, outdated

from cnc_tending.memory.v3.retrieval import VERSION_KEYS, retrieve, split_current
from cnc_tending.strategy.cell import versions


def test_experience_from_another_implementation_is_not_evidence() -> None:
    fresh = experience("carry", "brisk")
    old = outdated(experience("carry", "brisk"))
    usable, set_aside = split_current([fresh, old], versions())
    assert usable == [fresh] and set_aside == [old]
    found = retrieve(usable, "carry", option("carry", "brisk"), CONTEXT)
    assert [n.experience for n in found] == [fresh]


def test_every_recorded_version_key_is_checked() -> None:
    current = versions()
    assert set(VERSION_KEYS) <= set(current)
    for key in VERSION_KEYS:
        e = experience("carry", "brisk", version={**current, key: "older/0"})
        assert split_current([e], current) == ([], [e])
