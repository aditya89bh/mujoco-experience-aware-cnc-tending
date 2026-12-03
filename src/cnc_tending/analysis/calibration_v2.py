"""Phase 6B retrieval calibration runs and analysis (items 16-18).

``run`` executes a declared calibration matrix (paired branches, same
runner and explorer base as population-2) into a resumable checkpoint;
``analyse`` loads the population corpus (read-only) and scores the
declared candidates on the resulting decisions.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from cnc_tending.analysis.memory_benchmark import load_records
from cnc_tending.analysis.population_v2 import load_matrix, run_population
from cnc_tending.memory.configuration import MemoryConfig
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.persistence import load_valid
from cnc_tending.memory.v2 import calibration as cal
from cnc_tending.memory.v2.independence import configuration_index

RUN_INDEX = Path("docs/data/memory_population_episodes.jsonl")


def run(split: str, workers: int = 4, commit: str | None = None,
        out_dir: Path = Path("results/memory")) -> list[dict[str, Any]]:
    matrix, items = load_matrix(Path(f"experiments/memory_calibration_6b_{split}.json"))
    return run_population(items, matrix["run"], out_dir / f"{matrix['run']}.jsonl",
                          workers=workers, commit=commit)


def corpus(store: Path) -> list[RecoveryExperience]:
    opened = MemoryConfig(path=store, mode="read_only", role="validation").open()
    if opened is None:
        raise FileNotFoundError(store)
    return load_valid(opened)[0]


def snapshots_for_scales(records: Sequence[dict[str, Any]]) -> list[Any]:
    out = []
    for record in records:
        source = cal.source_of_seed(record["planned"]["seed"])
        out += [(e.before, source) for e in cal.experiences_of(record)]
    return out


def score(store: Path, records: Sequence[dict[str, Any]],
          configs: Sequence[cal.RetrievalConfig]) -> list[dict[str, Any]]:
    experiences = corpus(store)
    index = configuration_index(RUN_INDEX)
    found = cal.decisions(records)
    return [cal.evaluate(c, experiences, found, index) for c in configs]


def load(split: str, out_dir: Path = Path("results/memory")) -> list[dict[str, Any]]:
    return load_records(out_dir / f"calibration-{split}.jsonl")
