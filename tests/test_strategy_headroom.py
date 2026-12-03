"""Headroom matrix: best option vs the conventional pick (Phase 6C item 29)."""

from cnc_tending.analysis.strategy_headroom import matrix
from cnc_tending.strategy.options import CARRY_VARIATIONS

CARRY = dict(CARRY_VARIATIONS)


def rec(configuration: str, option: str, success: bool, time_s: float,
        slip: float = 0.0006, local: bool = True) -> dict:
    decision = {"choice": "carry", "valid": ["validated", "brisk", "careful"],
                "context": {"held": True, "lift_slip_m": slip, "finger_force_n": 40.0,
                            "grasp_closures": 1},
                "chosen": {"name": option,
                           "parameters": CARRY[option].as_dict()}}
    return {"configuration": configuration, "part": "billet", "variation": {},
            "choice": "carry", "option": option, "executed": True, "success": success,
            "cycle_time_s": time_s, "dropped": False, "terminal": {},
            "local": {"carry": {"success": local}}, "decisions": [decision]}


def test_conventional_pick_is_computed_from_the_recorded_context() -> None:
    records = [
        # a: conventional (brisk, low slip) is the fastest that completes.
        rec("a", "validated", True, 120), rec("a", "brisk", True, 112),
        rec("a", "careful", True, 140),
        # b: brisk drops the part; careful completes. Conventional loses.
        rec("b", "validated", False, 60, local=False),
        rec("b", "brisk", False, 50, local=False), rec("b", "careful", True, 141),
        # c: high lift slip, conventional picks careful; validated is faster.
        rec("c", "validated", True, 120, slip=0.004),
        rec("c", "brisk", False, 50, slip=0.004, local=False),
        rec("c", "careful", True, 140, slip=0.004)]
    m = matrix(records, "validated")
    rows = {r["configuration"]: r for r in m["rows"]}
    assert [rows[c]["conventional"] for c in "abc"] == ["brisk", "brisk", "careful"]
    assert rows["a"]["conventional_among_best"]
    assert rows["b"]["success_delta"] == 1 and not rows["b"]["conventional_among_best"]
    assert rows["c"]["time_delta_s"] == 20.0
    assert m["conventional_worse"] == 2
    assert m["conventional_worse_on_completion"] == 1
    assert m["conventional_worse_on_time_only"] == 1
    assert m["best_depends_on_configuration"]
