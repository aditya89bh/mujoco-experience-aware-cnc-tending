"""Canonical failure taxonomy."""

import pytest

from cnc_tending.failures.taxonomy import (
    TAXONOMY,
    FailureCategory,
    FailureId,
    describe,
)


def test_all_sixteen_scenarios_have_unique_ids_and_names() -> None:
    assert [f.value for f in FailureId] == [f"F{i:02d}" for i in range(1, 17)]
    assert set(TAXONOMY) == set(FailureId)
    assert len({info.name for info in TAXONOMY.values()}) == 16
    for fid, info in TAXONOMY.items():
        assert info.id is fid and info.description.endswith(".")


@pytest.mark.parametrize("fid", list(FailureId))
def test_every_scenario_has_a_valid_category(fid: FailureId) -> None:
    assert isinstance(describe(fid).category, FailureCategory)


def test_category_mapping_matches_the_phase_4_design() -> None:
    by_category = {c: sorted(f.value for f, i in TAXONOMY.items() if i.category is c)
                   for c in FailureCategory}
    assert by_category[FailureCategory.MACHINE_FAULT] == ["F11", "F15", "F16"]
    assert by_category[FailureCategory.ENVIRONMENTAL_VARIATION] == [
        "F01", "F02", "F03", "F04", "F07"]
    assert by_category[FailureCategory.PHYSICAL_DISTURBANCE] == [
        "F08", "F12", "F13", "F14"]
    assert by_category[FailureCategory.MANIPULATION_FAILURE] == [
        "F05", "F06", "F09", "F10"]


def test_unknown_identifier_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown failure identifier"):
        describe("F17")
