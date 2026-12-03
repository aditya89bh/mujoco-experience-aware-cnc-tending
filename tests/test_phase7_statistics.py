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
