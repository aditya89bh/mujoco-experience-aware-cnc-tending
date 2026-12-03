"""Phase 7 runner (items 17-25). Development seed 0 only: no evaluation
configuration is used to test or debug the runner."""

from __future__ import annotations

from typing import Any

import pytest

from cnc_tending.evaluation.cells import build_cell, make_selector
from cnc_tending.evaluation.controllers import CONTROLLERS
from cnc_tending.evaluation.matrix import Configuration, Episode
from cnc_tending.evaluation.runner import TimedSelector, injector, run_episode
from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.variations import PhysicalVariation

NOMINAL = PhysicalVariation.none()
# F09 high on the irregular part ends early: a short episode with recovery
SHORT = Configuration("test", "T", 0, "irregular", 0, NOMINAL, "F09", "high")
NORMAL = Configuration("test", "T", 1, "billet", 0, NOMINAL)


@pytest.fixture(scope="module")
def short_records() -> dict[str, dict[str, Any]]:
    return {name: run_episode(Episode(SHORT, name))
            for name in ("fixed", "memory-hybrid-v3")}


def test_every_controller_builds_its_own_cell() -> None:
    for name, s in CONTROLLERS.items():
        cell, handler = build_cell(name, "billet", 0, NOMINAL)
        assert isinstance(cell, StrategyCell) == (s.cell == "strategy")
        assert (handler is None) == (s.recovery == "fixed")
        if isinstance(cell, StrategyCell):
            assert cell.selector.name == make_selector(name).name  # type: ignore[union-attr]
            cell.stop_monitor()


def test_injector_follows_the_configuration() -> None:
    assert injector(NORMAL).plans == []
    assert len(injector(SHORT).plans) == 1


def test_timed_selector_passes_through() -> None:
    inner = make_selector("tuned-v3")
    timed = TimedSelector(inner)
    assert timed.name == inner.name and timed.explanations == []  # type: ignore[union-attr]


def test_episode_record(short_records: dict[str, dict[str, Any]]) -> None:
    fixed, hybrid = short_records["fixed"], short_records["memory-hybrid-v3"]
    for r in (fixed, hybrid):
        assert r["exception"] == "" and r["configuration"] == SHORT.id
        assert r["failure"]["verdict"] and set(r["local"]) == {"grip", "carry",
                                                               "insertion"}
    assert fixed["recovery_attempts"] == 0 and fixed["decisions"] == []
    assert hybrid["decisions"] and len(hybrid["selector_calls_s"]) == len(
        hybrid["decisions"]) == len(hybrid["memory"])


def test_paired_controllers_start_from_the_same_state() -> None:
    from cnc_tending.evaluation.cells import initial_state

    for part, seed, variation in (("billet", 0, NOMINAL),
                                  ("irregular", 3, _varied("irregular", 3))):
        states = set()
        for name in CONTROLLERS:
            cell, _ = build_cell(name, part, seed, variation)
            states.add(initial_state(cell))
            if isinstance(cell, StrategyCell):
                cell.stop_monitor()
        assert len(states) == 1
    a, _ = build_cell("fixed", "billet", 0, NOMINAL)
    b, _ = build_cell("fixed", "billet", 1, NOMINAL)
    assert initial_state(a) != initial_state(b)       # the seed's spawn jitter


def test_record_carries_initial_state(short_records: dict[str, dict[str, Any]]) -> None:
    assert len({r["initial_state"] for r in short_records.values()}) == 1


def _varied(part: str, seed: int) -> PhysicalVariation:
    from pathlib import Path

    from cnc_tending.environment.io import load_config
    from cnc_tending.strategy.variations import sample, with_fixture

    dims = load_config(Path("experiments") / f"{part}.json").workpiece.dimensions_m
    return with_fixture(sample(seed, dims), seed)


def _essentials(r: dict[str, Any]) -> tuple[Any, ...]:
    return (r["success"], r["failed_stage"], r["cycle_time_s"], r["recovery_attempts"],
            r["initial_state"], r["injection"],
            [(d["choice"], d["chosen"]["name"]) for d in r["decisions"]])


def test_no_global_random_draws() -> None:
    from cnc_tending.evaluation.randomness import audit

    found = audit()
    assert found["global"] == []
    assert {line.split(":")[0] for line in found["seeded"]} >= {
        "environment/reset.py", "strategy/variations.py", "failures/streams.py",
        "manipulation/planning.py"}


def test_global_generators_do_not_change_an_episode(
        short_records: dict[str, dict[str, Any]]) -> None:
    import random

    import numpy as np

    random.seed(12345)
    np.random.seed(54321)
    _ = np.random.random(1000), random.random()
    again = run_episode(Episode(SHORT, "memory-hybrid-v3"))
    assert _essentials(again) == _essentials(short_records["memory-hybrid-v3"])


def test_paired_episodes_share_the_failure_plan(
        short_records: dict[str, dict[str, Any]]) -> None:
    from cnc_tending.evaluation.exposure import consistency

    found = consistency(list(short_records.values()))
    assert found["plans_differ"] == [] and found["configurations"] == 1


def test_store_is_read_only(short_records: dict[str, dict[str, Any]]) -> None:
    from pathlib import Path

    from cnc_tending.evaluation import cells, stores
    from cnc_tending.evaluation.runner import check_store
    from cnc_tending.memory.v3 import store

    # the hybrid episode in the fixture read the store in this process
    loaded = cells._STORES[str(stores.STORE)]
    assert loaded == store.load(Path(stores.STORE))
    assert check_store("after")["file_sha256"] == stores.FILE_SHA256
    assert "experiences" not in short_records["memory-hybrid-v3"]


def test_a_changed_store_stops_the_run(tmp_path: Any) -> None:
    import shutil

    from cnc_tending.evaluation import stores
    from cnc_tending.evaluation.runner import check_store

    copy = tmp_path / "store.sqlite"
    shutil.copy(stores.STORE, copy)
    assert check_store("before", copy)["entries"] == stores.ENTRIES
    with copy.open("ab") as handle:
        handle.write(b"\0")
    with pytest.raises(RuntimeError, match="not the frozen store"):
        check_store("after", copy)


def test_records_follow_the_schema(short_records: dict[str, dict[str, Any]]) -> None:
    import json

    from cnc_tending.evaluation.fingerprints import controller_fingerprint
    from cnc_tending.evaluation.schema import validate

    for name, r in short_records.items():
        again = json.loads(json.dumps(r, default=str))
        assert validate(again) == [], name
        assert r["controller_fingerprint"] == controller_fingerprint(name)
        assert r["activation"]["activated"] in (True, False)
    broken = dict(short_records["fixed"])
    del broken["initial_state"]
    broken["success"] = 1
    assert validate(broken) == ["missing initial_state", "success is int"]


def test_an_exception_record_is_valid() -> None:
    from cnc_tending.evaluation.schema import validate

    r = {"schema": "phase7-episode/1", "key": "k", "run": "r", "group": "A",
         "configuration": "c", "part": "billet", "seed": 0, "controller": "fixed",
         "controller_fingerprint": "f", "selector": "", "recovery": "fixed",
         "runner": "phase7-runner/1", "variation": {}, "initial_state": "s",
         "failure_id": "", "severity": "", "exception": "ValueError: x",
         "success": False, "dropped": False, "recovery_attempts": 0,
         "wall_time_s": 1.0}
    assert validate(r) == []


def test_parallel_workers_give_the_sequential_records(
        tmp_path: Any, short_records: dict[str, dict[str, Any]]) -> None:
    from cnc_tending.evaluation.runner import read_records, run

    out = tmp_path / "p.jsonl"
    episodes = [Episode(SHORT, name) for name in short_records]
    report = run(episodes, out, workers=2)
    assert report["missing"] == [] and report["store_after"]["entries"] == 450
    for r in read_records(out):
        assert _essentials(r) == _essentials(short_records[r["controller"]])


def test_a_controller_exception_is_a_result(monkeypatch: Any) -> None:
    from cnc_tending.evaluation import runner
    from cnc_tending.evaluation.schema import validate

    def fails(*_: Any) -> Any:
        raise ValueError("planner found no path")
    monkeypatch.setattr(runner, "run_injected_cycle", fails)
    record = run_episode(Episode(NORMAL, "tuned-v3"))
    assert record["exception"] == "ValueError: planner found no path"
    assert record["success"] is False and validate(record) == []
