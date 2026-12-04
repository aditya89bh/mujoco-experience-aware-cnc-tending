import pytest

from cnc_tending.phase8 import partitions as p


def test_partitions_are_disjoint_from_every_earlier_one() -> None:
    found = p.audit()
    assert found["ok"] and found["blocks_inside_evaluation"]


def test_partition_lookup_and_requirements() -> None:
    assert p.partition_of_seed(7250) == "8-population"
    assert p.partition_of_seed(6300) == "6c-population"
    p.require(8010, "8-evaluation", "observation")
    with pytest.raises(ValueError):
        p.require(8010, "8-evaluation", "parts")
    with pytest.raises(ValueError):
        p.require(5100, "8-evaluation")
    assert "8-evaluation" not in p.STORABLE_8
    assert "8-development" not in p.STORABLE_8
