"""The cnc-failures command line."""

import json
from pathlib import Path

import pytest

from cnc_tending.failures.cli import main


def test_list_shows_every_scenario_with_its_levels(
        capsys: pytest.CaptureFixture[str]) -> None:
    main(["--list"])
    out = capsys.readouterr().out
    for index in range(1, 17):
        assert f"F{index:02d} " in out
    assert "not implemented" not in out
    assert "low: force_n=2" in out  # F05's calibrated levels


def test_a_scenario_run_prints_and_saves_its_evaluation(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "f15.json"
    main(["--scenario", "F15", "--severity", "medium", "--out", str(out)])
    printed = capsys.readouterr().out
    assert "prepare_machine" in printed and '"verdict": "detected"' in printed
    saved = json.loads(out.read_text())
    assert saved["injection"]["failure_id"] == "F15"
    assert saved["detection"]["first_kind"] == "machine_rejected"


def test_without_an_action_it_explains_the_choices() -> None:
    with pytest.raises(SystemExit):
        main([])
