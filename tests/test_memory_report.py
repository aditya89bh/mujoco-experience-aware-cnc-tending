"""Memory experiment reports reproduce from the committed episode records."""

import json
from pathlib import Path

from cnc_tending.analysis.memory_benchmark import load_records
from cnc_tending.analysis.memory_report import retrieval_report

EPISODES = Path("docs/data/memory_validation_episodes.jsonl")


def test_retrieval_report_reproduces() -> None:
    report = retrieval_report(load_records(EPISODES))
    stored = json.loads(Path("docs/data/memory_validation_retrieval.json").read_text())
    assert json.loads(json.dumps(report, sort_keys=True, default=str)) == stored
    for name in ("structured-memory", "hybrid-memory"):
        assert report[name]["incompatible_recommendations"] == 0
        assert report[name]["episodes"] == 60
