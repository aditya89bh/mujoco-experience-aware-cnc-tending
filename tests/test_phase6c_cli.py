"""``cnc-phase6c`` (item 38): dry runs, analyses and store refusal."""

import json
from pathlib import Path

import pytest

from cnc_tending.analysis.phase6c_cli import main


def test_dry_run_lists_the_declared_pilot(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "experiments/strategy_pilot_6c.json", "--out",
                 "unused.jsonl", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "150 episodes declared in pilot-6c" in out
    assert not Path("unused.jsonl").exists()


def test_table_and_pilot_report(tmp_path: Path) -> None:
    record = {"key": "k", "run": "r", "choice": "controller",
              "option": "memory-disabled-v3", "configuration": "billet|6616",
              "executed": True, "success": True, "cycle_time_s": 120.0,
              "recovery_attempts": 0, "local": {}, "memory": []}
    records = tmp_path / "pilot.jsonl"
    records.write_text(json.dumps(record) + "\n"
                       + json.dumps({**record, "key": "k2", "option": "tuned-v3"})
                       + "\n")
    out = tmp_path / "report.json"
    assert main(["pilot-report", str(records), "--out", str(out)]) == 0
    report = json.loads(out.read_text())
    assert report["paired_against_memory_disabled"] == {"tuned-v3": {"same": 1}}
    assert main(["table", str(records), "--out", str(tmp_path / "t.json")]) == 0


def test_build_store_refuses_pilot_experience(tmp_path: Path) -> None:
    from dataclasses import replace

    from v3_helpers import experience

    e = replace(experience("carry", "brisk"), seed=6616, partition="6c-pilot")
    records = tmp_path / "r.jsonl"
    records.write_text(json.dumps({"key": "k", "experiences":
                                   [e.to_entry().payload]}) + "\n")
    with pytest.raises(ValueError, match="may not enter"):
        main(["build-store", "--records", str(records), "--target",
              str(tmp_path / "s.sqlite")])
    assert not (tmp_path / "s.sqlite").exists()
