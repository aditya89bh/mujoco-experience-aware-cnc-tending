import json
from pathlib import Path

from cnc_tending.phase8 import execution


def _write(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))


def test_check_counts_missing_duplicates_and_not_valid(tmp_path: Path) -> None:
    matrix = "experiments/phase8_population.json"
    _write(tmp_path / execution.RESULTS[matrix], [
        {"key": "a"}, {"key": "a"},
        {"key": "b", "exception": "LookupError: deep not valid here"},
        {"key": "c", "exception": "RuntimeError: boom"}])
    out = execution.check(matrix, {"item": "19", "episodes": 4}, tmp_path)
    assert out["episodes"] == 3 and out["missing"] == 1 and out["duplicated"] == 1
    assert out["not_applicable"] == 1 and out["exceptions"] == 1
    assert out["status"] == "incomplete" and out["sha256"]
    _write(tmp_path / execution.RESULTS[matrix], [
        {"key": "a"}, {"key": "c", "exception": "RuntimeError: boom"}])
    out = execution.check(matrix, {"episodes": 2}, tmp_path)
    assert out["status"] == "complete" and out["exceptions"] == 1


def test_deferred_and_sequences(tmp_path: Path) -> None:
    assert execution.check("x", {"status": "deferred: reason"})["status"] == "deferred"
    matrix = "experiments/phase8_degradation.json"
    root = tmp_path / execution.RESULTS[matrix]
    _write(root / "s0__tuned.jsonl", [{"sequence": "s0", "cycle": k, "controller": "t"}
                                      for k in range(2)])
    out = execution.check(matrix, {"episodes": 2}, tmp_path)
    assert out["status"] == "complete" and out["episodes"] == 2
