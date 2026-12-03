"""Items 59-61: the reproducibility sample and the analysis command."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cnc_tending.evaluation.matrix import load
from cnc_tending.evaluation.reproduce import compare, reproduce, sample


def test_sample_is_the_protocol_rule() -> None:
    _, _, a = load(Path("experiments/phase7_group_a.json"))
    _, _, b = load(Path("experiments/phase7_group_b.json"))
    sa, sb = sample(a), sample(b)
    assert len(sa) == len(sb) == 15
    assert sorted({e.configuration.index for e in sa}) == [0, 1, 2]
    assert sorted({e.configuration.index for e in sb}) == [0, 3, 6]
    assert sorted({e.configuration.part for e in sa}) == ["billet", "cylinder",
                                                          "irregular"]
    assert sorted({e.configuration.severity for e in sb}) == ["high", "low", "medium"]


def test_compare_names_the_differing_fields() -> None:
    original: dict[str, Any] = {"key": "k", "success": True, "cycle_time_s": 100.0}
    found = compare([original], [{**original, "cycle_time_s": 101.0}])
    assert found["identical"] == 0 and found["rows"][0]["differences"] == [
        "cycle_time_s"]
    assert compare([original], [dict(original)])["identical"] == 1


def test_reruns_never_overwrite_the_originals(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    with pytest.raises(ValueError, match="must not be written over"):
        reproduce([], path, path)


def test_analyse_command(tmp_path: Path) -> None:
    from cnc_tending.evaluation.cli import main

    rows = [{"controller": c, "configuration": f"A{i:03d}|billet|1|n", "group": "A",
             "part": "billet", "failure_id": "", "severity": "", "exception": "",
             "success": True, "cycle_time_s": 100.0 + i, "dropped": False,
             "terminal": {"category": "completed"}, "recovery_attempts": 0}
            for i in range(4) for c in ("fixed", "tuned-v3", "memory-hybrid-v3",
                                        "memory-structured-v3", "memory-disabled-v3")]
    records = tmp_path / "r.jsonl"
    records.write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = tmp_path / "analysis.json"
    assert main(["analyse", str(records), "--out", str(out)]) == 0
    found = json.loads(out.read_text())
    assert found["episodes"] == 20
    assert found["statistics"]["primary"]["primary_outcome"]["same"] == 4


def test_tables_command(tmp_path: Path) -> None:
    from cnc_tending.evaluation.cli import main

    test_analyse_command(tmp_path)
    out = tmp_path / "tables.md"
    assert main(["tables", str(tmp_path / "r.jsonl"), "--analysis",
                 str(tmp_path / "analysis.json"), "--out", str(out)]) == 0
    text = out.read_text()
    assert "| `memory-hybrid-v3` | 4 | 4 (100.0 %" in text
    assert "memory-hybrid-v3 vs tuned-v3 (primary)" in text


def test_committed_reproduction_covers_the_sample_and_matched() -> None:
    found = json.loads(Path("docs/data/phase7_reproduction.json").read_text())
    for group in ("a", "b"):
        _, _, episodes = load(Path(f"experiments/phase7_group_{group}.json"))
        rows = found["groups"][group.upper()]["rows"]
        assert sorted(r["key"] for r in rows) == sorted(e.key for e in sample(episodes))
    assert found["episodes"] == found["identical"] == 30
