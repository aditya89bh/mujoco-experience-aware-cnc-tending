"""Phase 6C data partitions (in addition to the Phase 6 and 6B ones).

| partition        | seeds      |
| ---------------- | ---------- |
| 6c-development   | 6000-6199  |
| 6c-population    | 6200-6599  |
| 6c-pilot         | 6600-6799  |

Disjoint from every earlier partition and from the reserved Phase 7
evaluation range (5000-5999), which Phase 6C never reads or runs.
Experiences keep the store-level partition tag of the Phase 6 isolation
(``development`` / ``population`` / ``validation``) and add
``partition_6c`` for the finer partition.
"""

from __future__ import annotations

from cnc_tending.memory.provenance import SEED_RANGES, Partition
from cnc_tending.memory.v2.provenance import PARTITIONS_6B

PARTITIONS_6C: dict[str, range] = {
    "6c-development": range(6000, 6200),
    "6c-population": range(6200, 6600),
    "6c-pilot": range(6600, 6800),
}
STORE_PARTITION = {"6c-development": "development", "6c-population": "population",
                   "6c-pilot": "validation"}
RESERVED = SEED_RANGES[Partition.EVALUATION]


def partition_of_seed(seed: int) -> str:
    for name, seeds in PARTITIONS_6C.items():
        if seed in seeds:
            return name
    raise ValueError(f"seed {seed} is not in a Phase 6C partition")


def require(seed: int, partition: str) -> None:
    if seed in RESERVED:
        raise ValueError(f"seed {seed} is reserved for the Phase 7 evaluation")
    if partition_of_seed(seed) != partition:
        raise ValueError(f"seed {seed} is not in {partition}")


def all_ranges() -> dict[str, range]:
    """Every seed range of every phase, for disjointness checks."""
    out: dict[str, range] = {str(p.value): r for p, r in SEED_RANGES.items()}
    out.update(PARTITIONS_6B)
    out.update(PARTITIONS_6C)
    return out
