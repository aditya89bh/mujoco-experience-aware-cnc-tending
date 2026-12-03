"""The declared Phase 6B population matrix."""

from collections import defaultdict
from pathlib import Path

import pytest

from cnc_tending.analysis.population_v2 import GridReactive, build_store, load_matrix
from cnc_tending.memory.v2.provenance import partition_of_seed

MATRIX = Path("experiments/memory_population_6b.json")


def test_matrix_is_paired_on_population_seeds_and_within_budget() -> None:
    matrix, items = load_matrix(MATRIX)
    assert len(items) == 152 <= matrix["budget"]["episodes"]
    assert {partition_of_seed(i.seed) for i in items} == {"6b-population"}
    options: dict[str, set[str]] = defaultdict(set)
    for item in items:
        options[item.configuration].add(item.choice)
    f08 = [v for k, v in options.items() if k.startswith("F08")]
    assert f08 and all(len(v) == 4 for v in f08)            # every option, paired
    assert len({i.key for i in items}) == len(items)


def test_store_versions_are_never_rewritten(tmp_path: Path) -> None:
    target = tmp_path / "population" / "p2.sqlite"
    target.parent.mkdir()
    target.write_text("")
    with pytest.raises(FileExistsError):
        build_store(tmp_path / "base.sqlite", [], target)
    assert GridReactive().name == "reactive"
