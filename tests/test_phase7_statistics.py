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


def test_wilcoxon_matches_a_known_value() -> None:
    # With ties and a zero. scipy.stats.wilcoxon(d, correction=True,
    # method="approx", zero_method="wilcox") gives W = 5.5, p = 0.049602.
    d = [-2.0, -3.0, -1.0, -4.0, 1.0, -2.0, -5.0, 0.0, -6.0, 2.0]
    found = s.wilcoxon(d)
    assert found["n"] == 9 and found["w_plus"] == 5.5
    assert found["p_value"] == pytest.approx(0.0496019, abs=1e-6)
    # all 30 positive, 3 tied values: scipy gives p = 1.3277e-06
    d = [104.0 - (100 - i % 3) for i in range(30)]
    assert s.wilcoxon(d)["p_value"] == pytest.approx(1.327688e-06, rel=1e-5)
    assert s.wilcoxon([0.0, 0.0])["p_value"] == 1.0


def test_time_comparison_uses_both_completed_pairs() -> None:
    records = []
    for i in range(30):
        records += [rec("memory-hybrid-v3", i, cycle_time_s=100.0 - (i % 3)),
                    rec("tuned-v3", i, cycle_time_s=104.0)]
    records += [rec("memory-hybrid-v3", 30, cycle_time_s=60.0, success=False),
                rec("tuned-v3", 30, cycle_time_s=110.0)]
    found, _ = s.pairs(records, "memory-hybrid-v3", "tuned-v3")
    t = s.time_comparison(found)
    assert t["completed_cycle_saving_s"]["n"] == 30
    assert t["completed_cycle_saving_s"]["mean"] == pytest.approx(5.0)
    assert t["completed_cycle_saving_s"]["median"] == pytest.approx(5.0)
    assert t["completed_cycle_practical"] == "meaningful benefit"
    assert t["all_time_saving_s"]["n"] == 31
    part = t["time_per_completed_part"]
    assert part["a_s"] == pytest.approx((sum(100 - i % 3 for i in range(30)) + 60) / 30)
    assert part["b_s"] == pytest.approx((104 * 30 + 110) / 31)


def test_retry_comparison() -> None:
    records = []
    for i in range(40):
        records += [rec("memory-hybrid-v3", i, recovery_attempts=0),
                    rec("tuned-v3", i, recovery_attempts=2 if i < 10 else 0)]
    found, _ = s.pairs(records, "memory-hybrid-v3", "tuned-v3")
    r = s.retry_comparison(found)
    assert r["attempts_saved"]["mean"] == pytest.approx(0.5)
    assert (r["a_total"], r["b_total"], r["fewer"], r["more"]) == (0, 20, 10, 0)
    assert r["practical"] == "meaningful benefit"


def test_safety_comparison() -> None:
    records = []
    for i in range(100):
        records += [rec("memory-hybrid-v3", i), rec("tuned-v3", i)]
    found, _ = s.pairs(records, "memory-hybrid-v3", "tuned-v3")
    safe = s.safety_comparison(found)
    assert safe["a"]["unsafe"]["k"] == 0 and not safe["safety_increase"]
    assert safe["a"]["upper_bound_if_zero"] == pytest.approx(0.0295, abs=1e-4)
    records[0] = rec("memory-hybrid-v3", 0, dropped=True, success=False)
    found, _ = s.pairs(records, "memory-hybrid-v3", "tuned-v3")
    worse = s.safety_comparison(found)
    assert worse["only_a_unsafe"] == 1 and worse["safety_increase"]
    assert worse["p_value"] == 1.0 and worse["a"]["upper_bound_if_zero"] is None


def test_subgroups_by_workpiece() -> None:
    records = []
    for i, part in enumerate(["billet", "cylinder", "irregular"] * 2):
        group = "A" if i < 3 else "B"
        cfg = f"{group}{i:03d}|{part}|1|n"
        records += [rec("memory-hybrid-v3", i, group, configuration=cfg, part=part,
                        cycle_time_s=90.0 if part == "billet" else 100.0),
                    rec("tuned-v3", i, group, configuration=cfg, part=part)]
    found, _ = s.pairs(records, "memory-hybrid-v3", "tuned-v3")
    rows = s.by_workpiece(found)
    assert rows["all"]["status"].startswith("exploratory")
    assert rows["all"]["billet"]["pairs"] == 2 and rows["all"]["billet"]["better"] == 2
    assert rows["A"]["cylinder"]["same"] == 1
    assert rows["B"]["billet"]["mean_cycle_saving_s"] == pytest.approx(10.0)


def test_subgroups_by_scenario_record_exposure() -> None:
    records = []
    for i, (failure, fired) in enumerate([("F01", 1.0), ("F01", None), ("F02", 2.0)]):
        cfg = f"B{i:03d}|billet|1|{failure}-low"
        for name, at in (("memory-hybrid-v3", fired), ("tuned-v3", 1.5)):
            records.append(rec(name, i, "B", configuration=cfg, failure_id=failure,
                               severity="low",
                               injection={"injections": [{"activation_time_s": at}]}))
    found, _ = s.pairs(records, "memory-hybrid-v3", "tuned-v3")
    rows = s.by_scenario(found)
    assert rows["F01"]["pairs"] == 2
    assert rows["F01"]["exposure"] == {"both": 1, "neither": 0, "only_a": 0,
                                       "only_b": 1}
    assert rows["F02"]["exposure"]["both"] == 1


def test_subgroups_by_severity() -> None:
    records = []
    for i, severity in enumerate(["low", "high", "high"]):
        cfg = f"B{i:03d}|billet|1|F05-{severity}"
        records += [rec("memory-hybrid-v3", i, "B", configuration=cfg,
                        failure_id="F05", severity=severity,
                        success=severity == "low"),
                    rec("tuned-v3", i, "B", configuration=cfg, failure_id="F05",
                        severity=severity, success=False)]
    found, _ = s.pairs(records, "memory-hybrid-v3", "tuned-v3")
    rows = s.by_severity(found)
    assert rows["severity"]["low"]["better"] == 1
    assert rows["severity"]["high"]["same"] == 2
    assert rows["scenario_by_severity"]["F05 high"]["pairs"] == 2
