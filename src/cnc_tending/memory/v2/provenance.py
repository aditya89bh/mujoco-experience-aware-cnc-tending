"""Phase 6B data partitions (adds to the Phase 6 ones, which stay valid).

| partition        | seeds      |
| ---------------- | ---------- |
| 6b-development   | 3000-3099  |
| 6b-population    | 3100-3499  |
| 6b-calibration   | 3500-3699  |
| 6b-pilot         | 3700-3899  |

Disjoint from Phase 6 development (0-99), retired benchmarks (100-399),
Phase 6 population (1000-1999), Phase 6 validation (2000-2999) and the
reserved Phase 7 evaluation (5000-5999). Experiences recorded in the 6B
population keep the store-level partition tag ``population`` (so the
Phase 6 store isolation applies unchanged) and add ``phase: 6b`` and
``partition_6b`` for the finer partition.
"""

from __future__ import annotations

from cnc_tending.memory.provenance import SEED_RANGES, Partition

PARTITIONS_6B: dict[str, range] = {
    "6b-development": range(3000, 3100),
    "6b-population": range(3100, 3500),
    "6b-calibration": range(3500, 3700),
    "6b-pilot": range(3700, 3900),
}
STORE_PARTITION = {"6b-development": "development", "6b-population": "population",
                   "6b-calibration": "validation", "6b-pilot": "validation"}
RESERVED = SEED_RANGES[Partition.EVALUATION]
# The calibration partition is split once, before any calibration run:
# configurations are selected on the tuning half and evaluated on the
# held-out half.
CALIBRATION_SPLITS: dict[str, range] = {"tuning": range(3500, 3600),
                                        "held_out": range(3600, 3700)}


def split_of_seed(seed: int) -> str:
    for name, seeds in CALIBRATION_SPLITS.items():
        if seed in seeds:
            return name
    raise ValueError(f"seed {seed} is not a calibration seed")


def partition_of_seed(seed: int) -> str:
    for name, seeds in PARTITIONS_6B.items():
        if seed in seeds:
            return name
    for partition, seeds in SEED_RANGES.items():
        if seed in seeds:
            return partition.value
    raise ValueError(f"seed {seed} belongs to no declared partition")


def require(seed: int, *allowed: str) -> str:
    name = partition_of_seed(seed)
    if name not in allowed:
        raise ValueError(f"seed {seed} is a {name} seed; allowed here: {allowed}")
    return name


def provenance(seed: int, source_controller: str, source_commit: str, run: str,
               generation: str, **extra: str) -> dict[str, str]:
    fine = partition_of_seed(seed)
    return {"partition": STORE_PARTITION.get(fine, fine), "partition_6b": fine,
            "phase": "6b", "source_controller": source_controller,
            "source_commit": source_commit, "run": run, "generation": generation,
            **extra}
