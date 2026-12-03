"""cnc-phase6b: the reproducibility CLI for Phase 6B runs and analyses."""

import json
from pathlib import Path

import pytest

from cnc_tending.analysis import pilot_v2
from cnc_tending.analysis.phase6b_cli import main


def _record(arm: str, configuration: str, success: bool) -> dict:
    return {"key": f"{arm}|{configuration}", "arm": arm, "configuration": configuration,
            "success": success, "failed_stage": None if success else "extract",
            "cycle_time_s": 120.0, "dropped": False, "terminal": {"category": "x"},
            "traces": []}


def test_pilot_report_pairs_declared_comparisons(tmp_path: Path) -> None:
    records = [_record("reactive-v1", "F08|high|billet|1", False),
               _record("reactive-v2", "F08|high|billet|1", True)]
    src = tmp_path / "pilot.jsonl"
    src.write_text("".join(json.dumps(r) + "\n" for r in records))
    out = tmp_path / "report.json"
    assert main(["pilot-report", str(src), "--out", str(out)]) == 0
    report = json.loads(out.read_text())
    engineering = report["paired"]["A_engineering(reactive-v1->reactive-v2)"]
    assert engineering["helped"] == ["F08|high|billet|1"] and not engineering["harmed"]
    # Comparisons whose arms are absent are left out, not reported as empty.
    assert set(report["paired"]) == {"A_engineering(reactive-v1->reactive-v2)"}
    assert report["completion_by_scenario"]["reactive-v2"] == {"F08": "1/1"}


def test_declared_comparisons_name_declared_arms() -> None:
    matrix = json.loads(Path("experiments/memory_pilot_6b.json").read_text())
    arms = {a["name"] for a in matrix["arms"]}
    for base, other in pilot_v2.COMPARISONS.values():
        assert {base, other} <= arms


def test_command_is_required() -> None:
    with pytest.raises(SystemExit):
        main([])
