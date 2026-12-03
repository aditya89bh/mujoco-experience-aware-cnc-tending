"""Phase 6B pilot matrix and paired analysis."""

import json
from pathlib import Path

from cnc_tending.analysis.pilot_v2 import (
    Arm,
    compare,
    decisions_changed,
    load_matrix,
    retrieval_config,
    summary,
)
from cnc_tending.memory.provenance import SEED_RANGES, Partition
from cnc_tending.memory.v2.provenance import CALIBRATION_SPLITS, PARTITIONS_6B

MATRIX = Path("experiments/memory_pilot_6b.json")


def test_pilot_uses_only_fresh_pilot_seeds_and_pairs_every_arm() -> None:
    matrix, items = load_matrix(MATRIX)
    seeds = {i.seed for i in items}
    assert seeds <= set(PARTITIONS_6B["6b-pilot"])
    for other in (*PARTITIONS_6B["6b-population"], *PARTITIONS_6B["6b-calibration"],
                  *SEED_RANGES[Partition.EVALUATION]):
        assert other not in seeds
    arms = {a["name"] for a in matrix["arms"]}
    configurations = {i.configuration for i in items}
    assert len(items) == len(arms) * len(configurations)
    assert 120 <= len(items) <= 200
    assert not set(CALIBRATION_SPLITS["held_out"]) & seeds
    stores = {a.get("store", "") for a in matrix["arms"]}
    assert all(s.endswith(".sqlite") for s in stores if s)


def test_effect_arms_are_declared() -> None:
    arms = {a["name"]: a for a in json.loads(MATRIX.read_text())["arms"]}
    assert arms["structured-v2"]["retrieval"] == arms["structured-v2-pop1"]["retrieval"]
    assert arms["structured-v2"]["store"] != arms["structured-v2-pop1"]["store"]
    assert arms["structured-v2"]["store"] == arms["structured-v2-v1retrieval"]["store"]
    assert retrieval_config(Arm("x", "structured-memory-v2", "", "v1-style"),
                            {}).representation == "v1"


def record(arm: str, config: str, ok: bool, dropped: bool = False) -> dict:  # type: ignore[type-arg]
    return {"arm": arm, "configuration": config, "success": ok, "dropped": dropped,
            "failed_stage": "" if ok else "clamp", "cycle_time_s": 100.0,
            "terminal": {"category": "completed" if ok else "safe_stop"},
            "traces": [{"recommended": "x", "abstained": False}] if arm == "m" else []}


def test_paired_comparison_and_summary() -> None:
    rows = [record("r", "c1", False), record("m", "c1", True),
            record("r", "c2", True), record("m", "c2", False, dropped=True),
            record("r", "c3", True), record("m", "c3", True)]
    result = compare(rows, "r", "m")
    assert result["helped"] == ["c1"] and result["harmed"] == ["c2"]
    assert result["unchanged"] == 1 and result["unsafe_added"] == ["c2"]
    assert summary(rows)["m"]["unsafe"] == 1
    assert decisions_changed(rows, "m")["recommended"] == 3
