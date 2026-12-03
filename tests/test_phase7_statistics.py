"""Items 45-53: statistics on synthetic data with known answers."""

from __future__ import annotations

from typing import Any

import pytest

from cnc_tending.evaluation import statistics as s


def rec(controller: str, index: int, group: str = "A", **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "controller": controller, "configuration": f"{group}{index:03d}|billet|1|n",
        "group": group, "part": "billet", "failure_id": "", "severity": "",
        "exception": "", "success": True, "cycle_time_s": 100.0, "dropped": False,
        "terminal": {"category": "completed"}, "recovery_attempts": 0}
    base.update(extra)
    return base


def test_completion_rates_with_wilson_intervals() -> None:
    records = ([rec("tuned-v3", i) for i in range(8)]
               + [rec("tuned-v3", i, success=False) for i in range(8, 10)]
               + [rec("tuned-v3", i, "B", success=False) for i in range(10)])
    found = s.completion_rates(records)["tuned-v3"]
    assert found["A"]["rate"] == 0.8 and found["B"]["rate"] == 0.0
    assert found["all"]["k"] == 8 and found["all"]["n"] == 20
    # Wilson 95 % for 8/10: 0.490-0.943
    assert found["A"]["low"] == pytest.approx(0.490, abs=1e-3)
    assert found["A"]["high"] == pytest.approx(0.943, abs=1e-3)


def test_bootstrap_and_practical_classes() -> None:
    found = s.bootstrap_mean([1.0] * 10 + [0.0] * 90)
    assert found["mean"] == pytest.approx(0.1)
    assert 0.04 < found["low"] < 0.1 < found["high"] < 0.17
    assert s.bootstrap_mean([1.0, 2.0]) == s.bootstrap_mean([1.0, 2.0])  # seeded
    assert s.bootstrap_mean([])["mean"] is None
    assert s.practical(0.10, 0.04, 0.16, 0.05) == "meaningful benefit"
    assert s.practical(-0.10, -0.16, -0.04, 0.05) == "meaningful loss"
    assert s.practical(0.02, 0.01, 0.03, 0.05) == "detectable but small benefit"
    assert s.practical(0.0, -0.03, 0.04, 0.05) == "practically equivalent"
    assert s.practical(0.03, -0.03, 0.09, 0.05) == "inconclusive"


def test_paired_completion() -> None:
    records = []
    for i in range(20):
        records += [rec("memory-hybrid-v3", i, success=i < 12),
                    rec("tuned-v3", i, success=i < 10 or i == 19)]
    found = s.completion_comparison(records, "memory-hybrid-v3", "tuned-v3")
    assert (found["both"], found["only_a"], found["only_b"], found["neither"]) == (
        10, 2, 1, 7)
    assert found["p_value"] == pytest.approx(1.0)        # 2 vs 1 discordant
    assert found["difference"]["mean"] == pytest.approx(0.05)
    assert found["practical"] == "inconclusive"
