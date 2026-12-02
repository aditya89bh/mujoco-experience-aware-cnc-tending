"""Experience identity: deterministic, versioned, duplicate-proof."""

import pytest

from cnc_tending.memory.identity import (
    SCHEMA_VERSION,
    ExperienceIdentity,
    episode_id,
    fingerprint,
    outcome_key,
)


def test_identity_is_deterministic_and_opaque() -> None:
    a = episode_id("population-1", "A|reactive|F05|high|billet|1001")
    assert a == episode_id("population-1", "A|reactive|F05|high|billet|1001")
    assert a != episode_id("population-2", "A|reactive|F05|high|billet|1001")
    assert "F05" not in a and "1001" not in a
    first = ExperienceIdentity.create(a, 0, "reactive-v1", "cfg", 12.5)
    assert first == ExperienceIdentity.create(a, 0, "reactive-v1", "cfg", 12.5)
    assert first.experience_id != ExperienceIdentity.create(
        a, 1, "reactive-v1", "cfg", 12.5).experience_id
    assert first.schema_version == SCHEMA_VERSION
    assert outcome_key(a) not in {first.experience_id}


def test_round_trip_and_validation() -> None:
    identity = ExperienceIdentity.create("ep-1", 2, "structured-memory-v1", "f", 1.0)
    assert ExperienceIdentity.from_dict(identity.to_dict()) == identity
    with pytest.raises(ValueError):
        ExperienceIdentity("forged", "ep-1", 2, SCHEMA_VERSION, "x", "f", 1.0)
    with pytest.raises(ValueError):
        ExperienceIdentity.create("ep-1", -1, "x", "f", 1.0)
    with pytest.raises(ValueError):
        episode_id("", "key")


def test_fingerprint_is_order_independent() -> None:
    assert fingerprint({"a": 1, "b": [1, 2]}) == fingerprint({"b": [1, 2], "a": 1})
    assert fingerprint({"a": 1}) != fingerprint({"a": 2})
