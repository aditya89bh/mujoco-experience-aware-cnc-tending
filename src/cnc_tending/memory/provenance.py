"""Data partitions and provenance for memory experiments.

Seeds are partitioned before any memory experiment runs, so the same
episode can never serve two purposes:

| partition     | seeds      | used for                                        |
| ------------- | ---------- | ----------------------------------------------- |
| development   | 0-99       | implementation, debugging, feature engineering  |
| retired       | 100-399    | Phases 3-5 benchmarks (101-104, 201-206,        |
|               |            | 301-305); never used for memory                 |
| population    | 1000-1999  | recording experiences into memory stores        |
| validation    | 2000-2999  | Phase 6 memory experiments, configuration checks |
| evaluation    | 5000-5999  | reserved for the Phase 7 final evaluation       |

Leakage is prevented structurally:
- every recorded experience carries its episode's partition, and an
  ``IsolatedStore`` refuses entries from another partition, so
  validation or evaluation episodes cannot enter a population store;
- normalisation may only be fitted on development or population data
  (``memory.normalization.fit``), similarity weights are fixed and
  versioned (not tuned on any data), and the lexical vocabulary is built
  from the memory corpus itself;
- memory is read once, read-only, when a policy is built, and retrieval
  caches live only inside that policy object, so nothing carries over
  between experiments;
- episode identifiers hash the run label and the episode key, so equal
  seeds in different runs never share an identifier.
"""

from __future__ import annotations

from enum import StrEnum


class Partition(StrEnum):
    DEVELOPMENT = "development"
    RETIRED = "retired"
    POPULATION = "population"
    VALIDATION = "validation"
    EVALUATION = "evaluation"


SEED_RANGES: dict[Partition, range] = {
    Partition.DEVELOPMENT: range(0, 100),
    Partition.RETIRED: range(100, 400),
    Partition.POPULATION: range(1000, 2000),
    Partition.VALIDATION: range(2000, 3000),
    Partition.EVALUATION: range(5000, 6000),
}


def partition_of_seed(seed: int) -> Partition:
    for partition, seeds in SEED_RANGES.items():
        if seed in seeds:
            return partition
    raise ValueError(f"seed {seed} belongs to no declared partition")


def require(seed: int, *allowed: Partition) -> Partition:
    partition = partition_of_seed(seed)
    if partition not in allowed:
        raise ValueError(f"seed {seed} is a {partition.value} seed; "
                         f"allowed here: {[a.value for a in allowed]}")
    return partition


def provenance(seed: int, source_controller: str, source_commit: str, run: str,
               generation: str = "recorded") -> dict[str, str]:
    """Provenance attached to every experience recorded in an episode."""
    return {"partition": partition_of_seed(seed).value,
            "source_controller": source_controller,
            "source_commit": source_commit, "run": run, "generation": generation}
