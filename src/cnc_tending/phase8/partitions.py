"""Item 03: Phase 8 seed partitions.

| partition           | seeds      | use                                        |
| ------------------- | ---------- | ------------------------------------------ |
| 8-development       | 7000-7199  | feasibility checks, preliminary runs       |
| 8-population        | 7200-7499  | additional experience for the stores       |
| 8-transfer-population | 7500-7599 | experience collected in the second cell   |
| 8-calibration       | 7600-7699  | thresholds of the across-cycle controller  |
| 8-evaluation        | 8000-8999  | final Phase 8 evaluations only             |

The evaluation range is split into one block per experiment family, so
no two experiments share a configuration seed. Every range is disjoint
from every partition of Phases 6-6C and from the Phase 7 evaluation range
(5000-5999), which Phase 8 never runs again: no Phase 7 evaluation
episode can enter a memory store, and no Phase 8 store may hold an
experience from a development, calibration or evaluation seed.
"""

from __future__ import annotations

from typing import Any

PARTITIONS_8: dict[str, range] = {
    "8-development": range(7000, 7200),
    "8-population": range(7200, 7500),
    "8-transfer-population": range(7500, 7600),
    "8-calibration": range(7600, 7700),
    "8-evaluation": range(8000, 9000),
}
EVALUATION_BLOCKS: dict[str, range] = {
    "observation": range(8000, 8150),
    "parts": range(8150, 8300),
    "memory": range(8300, 8450),
    "multiple": range(8450, 8600),
    "degradation": range(8600, 8750),
    "transfer": range(8750, 8900),
    "reserve": range(8900, 9000),
}
# Partitions whose experience may enter a Phase 8 store (with the Phase 6C
# population experience of the frozen store).
STORABLE_8 = ("6c-population", "8-population", "8-transfer-population")


def partition_of_seed(seed: int) -> str:
    for name, seeds in PARTITIONS_8.items():
        if seed in seeds:
            return name
    from cnc_tending.memory.v3.provenance import partition_of_seed as phase6c

    return phase6c(seed)


def require(seed: int, partition: str, block: str = "") -> None:
    found = partition_of_seed(seed)
    if found != partition:
        raise ValueError(f"seed {seed} is in {found}, not {partition}")
    if block and seed not in EVALUATION_BLOCKS[block]:
        raise ValueError(f"seed {seed} is not in the {block} evaluation block")


def seeds(partition: str, block: str = "") -> range:
    return EVALUATION_BLOCKS[block] if block else PARTITIONS_8[partition]


def audit() -> dict[str, Any]:
    from cnc_tending.memory.v3.provenance import all_ranges

    earlier = all_ranges()
    clashes = sorted(f"{a}/{b}" for a, r in PARTITIONS_8.items()
                     for b, s in earlier.items() if set(r) & set(s))
    inner = sorted(f"{a}/{b}" for a, r in PARTITIONS_8.items()
                   for b, s in PARTITIONS_8.items() if a < b and set(r) & set(s))
    blocks = [s for b in EVALUATION_BLOCKS.values() for s in b]
    return {"clashes_with_earlier": clashes, "overlapping_phase8": inner,
            "blocks_disjoint": len(blocks) == len(set(blocks)),
            "blocks_inside_evaluation":
                set(blocks) <= set(PARTITIONS_8["8-evaluation"]),
            "ok": not clashes and not inner and len(blocks) == len(set(blocks))}
