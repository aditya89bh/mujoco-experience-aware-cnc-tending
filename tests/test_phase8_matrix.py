from pathlib import Path

from cnc_tending.phase8 import analysis, matrix, protocols
from cnc_tending.phase8.partitions import EVALUATION_BLOCKS

OBSERVATION = Path("experiments/phase8_observation.json")


def test_observation_matrix_is_the_declared_protocol() -> None:
    protocols.check(OBSERVATION)
    spec, configs, episodes = matrix.load(OBSERVATION)
    assert len(configs) == 144 and len(episodes) == 576
    units = {c.unit for c in configs}
    assert len(units) == 48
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
