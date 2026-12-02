"""cnc-memory and the memory options of cnc-failures."""

import json
from pathlib import Path

import pytest
from test_memory_policy_integration import HIGH
from test_memory_retrieval import stored

from cnc_tending.failures.cli import main as failures_main
from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.cli import main


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> object:
    main(list(argv))
    return json.loads(capsys.readouterr().out)


def test_inspect_snapshot_report_and_traces(tmp_path: Path,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    store = ExternalMemoryAdapter.open("sqlite", tmp_path / "m.sqlite")
    for i in range(3):
        store.record(stored(HIGH, index=i).to_entry())
    store.close()
    report = run(capsys, "--inspect", str(tmp_path / "m.sqlite"))
    assert report["experiences"] == 3                          # type: ignore[index]
    frozen = run(capsys, "--snapshot", str(tmp_path / "m.sqlite"),
                 str(tmp_path / "f.sqlite"))
    assert frozen["fingerprint"] == report["fingerprint"]      # type: ignore[index]
    episodes = "docs/data/memory_validation_episodes.jsonl"
    summary = run(capsys, "--report", episodes)
    assert "structured-memory" in summary["retrieval"]         # type: ignore[index]
    key = "V_observed|structured-memory|F05|high|irregular|2002"
    traces = run(capsys, "--traces", episodes, "--key", key)
    assert traces[key][-1]["confidence"] == "discourage"       # type: ignore[index]


def test_memory_controller_needs_a_store() -> None:
    with pytest.raises(SystemExit):
        failures_main(["--scenario", "F15", "--controller", "structured-memory"])
