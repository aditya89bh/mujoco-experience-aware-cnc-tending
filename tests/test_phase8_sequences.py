import json
from pathlib import Path
from typing import Any

import pytest

from cnc_tending.phase8 import degradation, sequences
from cnc_tending.phase8.partitions import EVALUATION_BLOCKS


def _matrix(tmp_path: Path) -> Path:
    path = tmp_path / "m.json"
    path.write_text(json.dumps({
        "run": "t", "partition": "8-evaluation", "block": "degradation", "seed": 1,
        "parts": ["billet", "cylinder"], "sequences_per_condition": 2,
        "conditions": ["grip-wear", "equipment-wear"],
        "controllers": ["tuned-v3"]}))
    return path


def test_sequences_degrade_step_by_step_on_their_own_parts(tmp_path: Path) -> None:
    _, specs = sequences.load(_matrix(tmp_path))
    assert len(specs) == 4
    seeds = [c.seed for s in specs for c in s.cycles]
    assert len(seeds) == len(set(seeds)) == 4 * degradation.CYCLES
    assert set(seeds) <= set(EVALUATION_BLOCKS["degradation"])
    grip = specs[0]
    friction = [dict(c.wear)["pad_friction"] for c in grip.cycles]
    assert friction[0] == 1.0 and friction[-1] == pytest.approx(0.45)
    assert friction == sorted(friction, reverse=True)
    assert all(c.sequence == grip.id and c.part == grip.part for c in grip.cycles)
    assert [c.cycle for c in grip.cycles] == list(range(degradation.CYCLES))


def test_jobs_run_in_order_see_only_earlier_cycles_and_resume(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, specs = sequences.load(_matrix(tmp_path))
    seen: list[list[int]] = []

    def fake(episode: Any, selector: Any = None, finish: Any = None) -> Any:
        return {"key": episode.key, "controller": episode.controller,
                "cycle": episode.configuration.cycle}, None

    def history(done: list[dict[str, Any]]) -> Any:
        seen.append([r["cycle"] for r in done])
        return None

    monkeypatch.setattr(sequences.runner, "execute", fake)
    monkeypatch.setitem(sequences.HISTORY_SELECTORS, "tuned-v3", history)
    out = tmp_path / "job.jsonl"
    short = sequences.SequenceSpec(specs[0].id, specs[0].condition, specs[0].part,
                                   specs[0].cycles[:3])
    sequences.run_job(short, "tuned-v3", out)
    assert seen == [[], [0], [0, 1]]
    seen.clear()
    sequences.run_job(specs[0], "tuned-v3", out)     # resumes at cycle 3
    assert seen[0] == [0, 1, 2] and len(seen) == degradation.CYCLES - 3
