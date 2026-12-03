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
