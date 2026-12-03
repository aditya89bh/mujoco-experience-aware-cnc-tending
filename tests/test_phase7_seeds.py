"""The Phase 7 evaluation seeds have never been used (item 12)."""

from cnc_tending.evaluation.seeds import GROUP_SEEDS, PHASE7, audit


def test_groups_split_the_reserved_range() -> None:
    a, b = GROUP_SEEDS["A"], GROUP_SEEDS["B"]
    assert set(a) | set(b) == set(PHASE7) and not set(a) & set(b)


def test_reserved_range_is_unused() -> None:
    report = audit()
    assert report["clean"], report
    assert report["files_checked"] > 20
