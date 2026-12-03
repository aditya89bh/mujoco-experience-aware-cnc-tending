"""Item 23: resumable, append-only evaluation records (a stand-in
episode function, so no simulation runs)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cnc_tending.evaluation.matrix import Configuration, Episode
from cnc_tending.evaluation.runner import completeness, read_records, run
from cnc_tending.strategy.variations import PhysicalVariation

CONFIGS = [Configuration("test", "T", i, "billet", i, PhysicalVariation.none())
           for i in range(3)]
EPISODES = [Episode(c, name) for c in CONFIGS for name in ("fixed", "tuned-v3")]


def stand_in(episode: Episode) -> dict[str, Any]:
    c = episode.configuration
    return {"schema": "phase7-episode/1", "key": episode.key, "run": c.run,
            "group": c.group, "configuration": c.id, "part": c.part, "seed": c.seed,
            "controller": episode.controller, "controller_fingerprint": "f",
            "selector": "", "recovery": "", "runner": "test", "variation": {},
            "initial_state": "s", "failure_id": "", "severity": "",
            "exception": "stand-in", "success": False, "dropped": False,
            "recovery_attempts": 0, "wall_time_s": 0.0}


class Interrupted(Exception):
    pass


def interrupted_after(n: int) -> Any:
    calls = []

    def runner(episode: Episode) -> dict[str, Any]:
        if len(calls) == n:
            raise Interrupted
        calls.append(episode.key)
        return stand_in(episode)
    return runner


def test_interrupted_run_resumes_without_repeating(tmp_path: Path) -> None:
    out = tmp_path / "a.jsonl"
    with pytest.raises(Interrupted):
        run(EPISODES, out, runner=interrupted_after(2), check=False)
    first = out.read_text()
    assert len(read_records(out)) == 2
    report = run(EPISODES, out, runner=stand_in, check=False)
    assert report["ran"] == 4 and report["skipped"] == 2
    assert report["missing"] == report["duplicates"] == []
    assert out.read_text().startswith(first)        # nothing rewritten
    assert run(EPISODES, out, runner=stand_in, check=False)["ran"] == 0


def test_a_cut_off_line_is_kept_aside(tmp_path: Path) -> None:
    out = tmp_path / "a.jsonl"
    run(EPISODES[:2], out, runner=stand_in, check=False)
    with out.open("a") as stream:
        stream.write(json.dumps(stand_in(EPISODES[2]))[:40])
    report = run(EPISODES, out, runner=stand_in, check=False)
    assert report["ran"] == 4 and report["records"] == 6
    assert (tmp_path / "a.jsonl.partial").read_text().startswith('{"schema"')


def test_duplicates_and_undeclared_records_stop_the_run(tmp_path: Path) -> None:
    out = tmp_path / "a.jsonl"
    line = json.dumps(stand_in(EPISODES[0])) + "\n"
    out.write_text(line * 2)
    with pytest.raises(RuntimeError, match="1 duplicate"):
        run(EPISODES, out, runner=stand_in, check=False)
    out.write_text(json.dumps(stand_in(Episode(CONFIGS[0], "memory-hybrid-v3"))) + "\n")
    with pytest.raises(RuntimeError, match="1 undeclared"):
        run(EPISODES, out, runner=stand_in, check=False)


def test_missing_episodes_are_reported() -> None:
    found = completeness(EPISODES, [stand_in(e) for e in EPISODES[1:]])
    assert found["missing"] == [EPISODES[0].key] and found["records"] == 5


def test_an_invalid_record_is_not_written(tmp_path: Path) -> None:
    out = tmp_path / "a.jsonl"

    def broken(episode: Episode) -> dict[str, Any]:
        record = stand_in(episode)
        del record["seed"]
        return record
    with pytest.raises(RuntimeError, match="missing seed"):
        run(EPISODES, out, runner=broken, check=False)
    assert read_records(out) == []


def crash_once(marker: str, episode: Episode) -> dict[str, Any]:
    """Kills its worker process the first time it runs an episode."""
    import os

    path = Path(marker)
    if episode.controller == "tuned-v3" and episode.configuration.index == 0 \
            and not path.exists():
        path.write_text("crashed")
        os._exit(1)
    return stand_in(episode)


def test_a_dead_worker_is_retried_and_logged(tmp_path: Path) -> None:
    from functools import partial

    out = tmp_path / "a.jsonl"
    report = run(EPISODES, out, workers=2,
                 runner=partial(crash_once, str(tmp_path / "marker")), check=False)
    assert report["missing"] == report["duplicates"] == [] and report["records"] == 6
    errors = (tmp_path / "a.jsonl.errors.jsonl").read_text().splitlines()
    assert errors and all("BrokenProcessPool" in e for e in errors)


def test_cli_dry_run_and_check(tmp_path: Path, capsys: Any) -> None:
    from cnc_tending.evaluation.cli import main

    assert main(["run", "experiments/phase7_group_a.json", "--out",
                 str(tmp_path / "x.jsonl"), "--dry-run"]) == 0
    assert "780 episodes, 156 configurations" in capsys.readouterr().out
    assert main(["check", "experiments/phase7_group_b.json",
                 str(tmp_path / "none.jsonl")]) == 1
    assert '"missing": "720 items"' in capsys.readouterr().out
