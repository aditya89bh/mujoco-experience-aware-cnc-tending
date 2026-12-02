"""Memory port contract types."""

import pytest

from cnc_tending.memory.contracts import EntryQuery, MemoryEntry


def entry(**overrides: object) -> MemoryEntry:
    values: dict[str, object] = dict(entry_id="e1", kind="recovery_attempt",
                                     action_type="retry_grasp", success=True,
                                     summary="verified")
    values.update(overrides)
    return MemoryEntry(**values)  # type: ignore[arg-type]


def test_valid_entry() -> None:
    assert entry().success


@pytest.mark.parametrize("field", ["entry_id", "kind", "action_type", "summary"])
def test_blank_fields_rejected(field: str) -> None:
    with pytest.raises(ValueError):
        entry(**{field: "  "})


def test_duplicate_tags_rejected() -> None:
    with pytest.raises(ValueError):
        entry(tags=("a", "a"))


def test_query_limit_positive() -> None:
    with pytest.raises(ValueError):
        EntryQuery(limit=0)


def test_contracts_are_simulator_independent() -> None:
    import cnc_tending.memory.contracts as contracts
    source = open(contracts.__file__).read()
    assert "mujoco" not in source and "cnc_tending" not in source
