"""Item 41: the declared analyses run on records of the expected shape."""

from __future__ import annotations

from typing import Any

from cnc_tending.phase8 import report


def _cycle(seq: str, controller: str, cycle: int, ok: bool) -> dict[str, Any]:
    return {"sequence": seq, "controller": controller, "cycle": cycle,
            "condition": "grip-wear", "success": ok, "dropped": False,
            "exception": "", "recovery_attempts": 0, "cycle_time_s": 100.0,
            "configuration": f"{seq}|c{cycle}", "unit": seq, "decisions": [],
            "local": {}, "memory": []}


def test_sequence_sign_counts_sequences_not_cycles() -> None:
    rows = []
    for s, (a_ok, b_ok) in {"s1": (8, 5), "s2": (6, 6), "s3": (7, 8)}.items():
        for k in range(8):
            rows.append(_cycle(s, "A", k, k < a_ok))
            rows.append(_cycle(s, "B", k, k < b_ok))
    found = report.sequence_sign(rows, "A", "B")
    assert (found["sequences"], found["better"], found["same"], found["worse"]) == \
        (3, 1, 1, 1)
    assert found["completed_a"] == 21 and found["completed_b"] == 19
    late = report.sequence_sign(rows, "A", "B", report.LATE)
    assert late["completed_a"] == 4 + 2 + 3 and late["completed_b"] == 1 + 2 + 4


def test_degradation_report_runs_on_sequences() -> None:
    rows = [_cycle("s1", c, k, True) for c in (
        "tuned-v3", "conventional-online-p8", "memory-hybrid-v3",
        "memory-hybrid-updating-p8") for k in range(8)]
    found = report.degradation(rows)
    assert found["primary_hybrid_vs_tuned"]["same"] == 1
    assert set(found["secondary"]) == {"updating vs frozen", "online vs tuned",
                                       "updating vs online"}
    assert found["check"]["episodes"] == 32
