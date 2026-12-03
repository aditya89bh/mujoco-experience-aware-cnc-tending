"""Phase 7 evaluation matrices (items 13-15)."""

from collections import Counter
from pathlib import Path

from cnc_tending.evaluation.matrix import load
from cnc_tending.evaluation.seeds import GROUP_SEEDS

A = Path("experiments/phase7_group_a.json")
B = Path("experiments/phase7_group_b.json")
FIVE = {"fixed", "tuned-v3", "memory-structured-v3", "memory-hybrid-v3",
        "memory-disabled-v3"}


def test_group_a_normal_variation() -> None:
    _, configs, episodes = load(A)
    assert len(configs) == 156 and len(episodes) == 780
    assert Counter(c.part for c in configs) == {"billet": 52, "cylinder": 52,
                                                "irregular": 52}
    assert {c.seed for c in configs} <= set(GROUP_SEEDS["A"])
    assert len({c.seed for c in configs}) == 156
    assert all(not c.failure_id for c in configs)
    assert all(c.variation.mass_kg is not None and c.variation.jaw_friction
               for c in configs)
    assert {e.controller for e in episodes} == FIVE
    # deterministic expansion
    assert [c.id for c in load(A)[1]] == [c.id for c in configs]


def test_group_b_injected_failures() -> None:
    from cnc_tending.failures.configuration import FailureScenarioConfig
    from cnc_tending.failures.scenarios import plan
    from cnc_tending.failures.severity import Severity
    from cnc_tending.failures.taxonomy import FailureId

    _, configs, episodes = load(B)
    assert len(configs) == 144 and len(episodes) == 720
    cells = Counter((c.failure_id, c.severity) for c in configs)
    assert len(cells) == 48 and set(cells.values()) == {3}
    assert {c.seed for c in configs} <= set(GROUP_SEEDS["B"])
    assert not {c.seed for c in configs} & {c.seed for c in load(A)[1]}
    for c in configs:
        assert c.variation.mass_kg is None and c.variation.fixture_offset_m == (0, 0)
        if c.failure_id in ("F02", "F10"):
            assert c.part != "cylinder"
        # every scenario applies to its workpiece (raises otherwise)
        plan(FailureScenarioConfig(FailureId(c.failure_id), Severity(c.severity),
                                   options=dict(c.options)), c.part)
    assert all(dict(c.options) == {"target": "raw_workpiece"}
               for c in configs if c.failure_id == "F14")


def test_balance_and_coverage_recorded() -> None:
    import json

    from cnc_tending.evaluation.matrix import balance

    a, b = balance(load(A)[1]), balance(load(B)[1])
    assert json.loads(Path("docs/data/phase7_balance.json").read_text()) == {
        "A": json.loads(json.dumps(a)), "B": json.loads(json.dumps(b))}
    # Group A spans the sampler's ranges on every workpiece
    for part in ("billet", "cylinder", "irregular"):
        v = a["variation"][part]
        assert v["mass_kg"]["min"] < 0.35 and v["mass_kg"]["max"] > 1.05
        assert v["friction"]["min"] < 0.4 and v["friction"]["max"] > 0.9
        assert v["yaw_deg"]["min"] < -6 and v["yaw_deg"]["max"] > 6
    # Group B: balanced severities; the documented workpiece imbalance
    assert b["severities"] == {"low": 48, "medium": 48, "high": 48}
    assert b["parts"] == {"billet": 48, "cylinder": 42, "irregular": 54}
    assert set(b["variation"].values()) == {"nominal"}
