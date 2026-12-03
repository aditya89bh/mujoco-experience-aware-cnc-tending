"""Phase 6B retrieval calibration runs and analysis (items 16-18).

``run`` executes a declared calibration matrix (paired branches, same
runner and explorer base as population-2) into a resumable checkpoint;
``analyse`` loads the population corpus (read-only) and scores the
declared candidates on the resulting decisions.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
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


def strip(result: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in result.items() if k != "rows"}


def oracle_headroom(found: Sequence[Any]) -> dict[str, int]:
    """How often any decision rule could beat the reactive default at all:
    paired branches where the default failed but another option worked."""
    return {
        "decisions": len(found),
        "local_default_worse_than_best": sum(
            not d.local[d.default] and any(d.local.values())
            for d in found if d.default in d.local),
        "episode_default_worse_than_best": sum(
            not d.episode[d.default] and any(d.episode.values())
            for d in found if d.default in d.episode),
        "default_not_run": sum(d.default not in d.local for d in found),
        "all_options_same_episode_outcome": sum(len(set(d.episode.values())) == 1
                                                for d in found),
        "default_strictly_better_local": sum(
            d.local.get(d.default, False) and not all(d.local.values())
            for d in found)}


def calibrate(store: Path, population1: Path | None = None,
              out_dir: Path = Path("results/memory")) -> tuple[dict[str, Any],
                                                               dict[str, Any]]:
    """Items 16-18 end to end: fit scales and select the representation
    and thresholds on the tuning half only, then score the selection once
    on the held-out half. Returns (selected configuration, report)."""
    experiences = corpus(store)
    index = configuration_index(RUN_INDEX)
    tuning = load("tuning", out_dir)
    found = cal.decisions(tuning)
    scales = cal.fit_scales(snapshots_for_scales(tuning))
    candidates = cal.candidates(scales)
    stage1 = [cal.evaluate(c, experiences, found, index) for c in candidates]
    chosen = cal.select(stage1)
    base = next((c for c in candidates if c.name == chosen.get("config")),
                candidates[1])     # declared fallback: v2 with fitted scales
    grid = cal.threshold_grid(base)
    stage2 = [cal.evaluate(c, experiences, found, index) for c in grid]
    thresholds = cal.select_thresholds(grid, stage2)
    final = next((c for c in grid if c.name == thresholds.get("config")), base)
    selected = {"name": "retrieval-v2", "base": base.name,
                "representation": final.representation, "scales": dict(final.scales),
                "min_similarity": final.min_similarity,
                "min_support": final.min_support, "margin": final.margin,
                "selected_on": "calibration tuning half (seeds 3500-3599) only",
                "stage1_choice": strip(chosen), "threshold_choice": thresholds}
    held = cal.decisions(load("held_out", out_dir))
    default = cal.RetrievalConfig("v2-default-thresholds", scales=dict(final.scales))
    held_results = [cal.evaluate(c, experiences, held, index)
                    for c in (cal.V1, default, final)]
    report: dict[str, Any] = {
        "tuning_decisions": len(found), "held_out_decisions": len(held),
        "stage1_tuning": [strip(r) for r in stage1],
        "threshold_grid_tuning": [dict(strip(r), min_similarity=c.min_similarity,
                                       min_support=c.min_support, margin=c.margin)
                                  for c, r in zip(grid, stage2, strict=True)],
        "selected": selected, "held_out": [strip(r) for r in held_results]}
    if population1 is not None:
        report["held_out_selected_on_population1"] = strip(
            cal.evaluate(final, corpus(population1), held, index))
    report["held_out_rows_selected"] = held_results[-1]["rows"]
    report["oracle_headroom"] = {"tuning": oracle_headroom(found),
                                 "held_out": oracle_headroom(held)}
    return selected, report
