"""Evidence independence accounting."""

import json
from dataclasses import replace
from pathlib import Path

from test_memory_policy_integration import HIGH
from test_memory_retrieval import stored

from cnc_tending.memory.identity import ExperienceIdentity
from cnc_tending.memory.v2.independence import (
    accounting,
    configuration_index,
    opaque,
    unit,
)


def at(episode: str, index: int, **provenance: str):  # type: ignore[no-untyped-def]
    return replace(stored(HIGH, index=1),
                   identity=ExperienceIdentity.create(episode, index, "r", "c", 1.0),
                   provenance={"partition": "population", **provenance})


def test_units_from_provenance_index_or_episode(tmp_path: Path) -> None:
    run_index = tmp_path / "index.jsonl"
    run_index.write_text(json.dumps({"episode_id": "ep-a",
                                     "key": "P|explore|F08|high|billet|1001"}) + "\n")
    index = configuration_index(run_index)
    assert unit(at("ep-a", 0), index) == opaque("F08|high|billet|1001")
    assert "F08" not in unit(at("ep-a", 0), index)            # opaque
    assert unit(at("ep-z", 0, configuration="cfg1"), index) == "cfg1"
    assert unit(at("ep-q", 0), index) == "ep-q"


def test_accounting_separates_kinds_of_repetition() -> None:
    corpus = [at("ep-a", 0, configuration="c1"), at("ep-a", 1, configuration="c1"),
              at("ep-b", 0, configuration="c1"), at("ep-c", 0, configuration="c2")]
    report = accounting(corpus)
    assert report["records"] == 4 and report["episodes"] == 3
    assert report["repeated_attempts_within_episode"] == 1
    assert report["independent_configurations"] == 2
    assert report["repeated_configurations"] == 1
    assert report["duplicate_records"] == 3        # identical content, kept anyway
