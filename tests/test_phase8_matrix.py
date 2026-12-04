from pathlib import Path

from cnc_tending.phase8 import analysis, matrix, protocols
from cnc_tending.phase8.partitions import EVALUATION_BLOCKS

OBSERVATION = Path("experiments/phase8_observation.json")


def test_observation_matrix_is_the_declared_protocol() -> None:
    protocols.check(OBSERVATION)
    spec, configs, episodes = matrix.load(OBSERVATION)
    assert len(configs) == 36 and len(episodes) == 108
    units = {c.unit for c in configs}
    assert len(units) == 12
    assert all(c.seed in EVALUATION_BLOCKS["observation"] for c in configs)
    by_unit: dict[str, list] = {}
    for c in configs:
        by_unit.setdefault(c.unit, []).append(c)
    for group in by_unit.values():
        assert sorted(c.observation for c in group) == ["accurate", "large", "mild"]
        assert len({(c.seed, c.variation) for c in group}) == 1


def _record(unit: str, controller: str, level: str, success: bool,
            grip: str = "centred", changed: bool = False) -> dict:
    return {"unit": unit, "configuration": f"{unit}|{level}", "controller": controller,
            "observation": level, "success": success, "cycle_time_s": 100.0,
            "recovery_attempts": 0, "dropped": False, "terminal": {},
            "local": {"grip": {"success": success}},
            "decisions": [{"choice": "grip", "chosen": {"name": grip}}],
            "memory": [{"choice": "grip", "changed": changed,
                        "reason": "more reliable" if changed else "no memory"}]}


def test_analysis_summaries_and_stability() -> None:
    rows = [_record("u1", "m", "accurate", True),
            _record("u1", "m", "large", False, grip="yaw-aligned", changed=True),
            _record("u1", "t", "accurate", True),
            _record("u1", "t", "large", True)]
    s = analysis.summary([r for r in rows if r["controller"] == "m"])
    assert s["completed"] == 1 and s["memory"]["changed"] == 1
    assert s["memory"]["incorrect"] == 1 and s["memory"]["abstained"] == 1
    st = analysis.stability(rows)
    assert st["m"]["large"]["share"] == 0.0 and st["t"]["large"]["share"] == 1.0
    d = analysis.degradation(rows, "m", "observation", "large", "accurate")
    assert d["pairs"] == 1 and d["worse"] == 1


def _raising(episode: object) -> dict[str, object]:
    raise RuntimeError("finisher broke")


def test_a_worker_error_is_recorded_not_lost(tmp_path: Path) -> None:
    from cnc_tending.evaluation.runner import read_records
    from cnc_tending.phase8 import runner
    from cnc_tending.phase8.runner import Configuration, Episode
    from cnc_tending.strategy.variations import PhysicalVariation

    episodes = [Episode(Configuration("t", "dev", i, "billet", 7000 + i,
                                      PhysicalVariation.none()), "tuned-v3")
                for i in range(3)]
    out = tmp_path / "r.jsonl"
    result = runner.run(episodes, out, workers=2, runner=_raising)
    assert result["missing"] == [] and result["records"] == 3
    records = read_records(out)
    assert all(r["harness_error"] and "finisher broke" in r["exception"]
               for r in records)


def test_multiple_failure_matrix_conditions() -> None:
    path = Path("experiments/phase8_multiple.json")
    protocols.check(path)
    _, configs, episodes = matrix.load(path)
    assert len(episodes) == 72 and len({c.unit for c in configs}) == 8
    assert all(c.seed in EVALUATION_BLOCKS["multiple"] for c in configs)
    by_unit: dict[str, list] = {}
    for c in configs:
        by_unit.setdefault(c.unit, []).append(c)
    for found in by_unit.values():
        combined, first, second = found
        assert len(combined.failures) == 2
        assert first.failures == ((combined.failures[0][0], "medium", "default"),)
        assert second.failures == ((combined.failures[1][0], "medium", "default"),)
        ids = {f[0] for f in combined.failures}
        if ids & {"F02", "F10"}:
            assert combined.part != "cylinder"


def test_reduced_designs_are_prefixes_of_the_declared_full_designs() -> None:
    """The declared reduction keeps the first units of each full design
    (same seeds, same variations), so no unit was chosen."""
    import json

    full_units = {"observation": 16, "parts": 10, "memory": 13, "transfer": 10}
    for name, n in full_units.items():
        path = Path(f"experiments/phase8_{name}.json")
        reduced = json.loads(path.read_text())
        full = {**reduced, "units_per_part": n}
        small = matrix.configurations(reduced)
        big = matrix.configurations(full)
        assert small == big[:len(small)], name
