"""Item 54: the preflight matrices use development seeds only."""

from pathlib import Path

from cnc_tending.evaluation.matrix import load
from cnc_tending.evaluation.seeds import PHASE7, PREFLIGHT_SEEDS, audit


def test_preflight_uses_development_seeds_only() -> None:
    for name in ("normal", "failures"):
        _, configs, episodes = load(Path(f"experiments/phase7_preflight/{name}.json"))
        assert {c.seed for c in configs} <= set(PREFLIGHT_SEEDS)
        assert not {c.seed for c in configs} & set(PHASE7)
        assert len({e.controller for e in episodes}) == 5
    assert audit()["clean"]


def test_preflight_passed() -> None:
    import json

    found = json.loads(Path("docs/data/phase7_preflight.json").read_text())
    assert found["passed"] and found["records"] == 50 and found["problems"] == []
    assert found["interrupted_at"] == 17
