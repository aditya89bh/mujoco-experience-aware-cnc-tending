from cnc_tending.failures.engine import FailureInjector
from cnc_tending.failures.lifecycle import LifecycleState
from cnc_tending.phase8.failures import MultipleFailureInjector
from cnc_tending.phase8.runner import Configuration, build_cell, injector
from cnc_tending.strategy.variations import PhysicalVariation


def _config(*failures: tuple[str, str, str]) -> Configuration:
    return Configuration("t", "dev", 0, "billet", 7021, PhysicalVariation.none(),
                         failures=failures)


def test_single_failure_path_is_unchanged() -> None:
    found = injector(_config(("F07", "medium", "default")))
    assert type(found) is FailureInjector and len(found.plans) == 1
    assert injector(_config()).enabled is False


def test_two_failures_activate_with_their_own_streams() -> None:
    c = _config(("F02", "medium", "default"), ("F07", "medium", "default"))
    plan = injector(c)
    assert isinstance(plan, MultipleFailureInjector) and len(plan.plans) == 2
    cell, _ = build_cell(c, "tuned-v3")
    plan.attach(cell, c.part, c.seed)        # both trigger at the episode start
    states = [p.lifecycle.state for p in plan.plans]
    assert all(s in (LifecycleState.ACTIVE, LifecycleState.COMPLETED) for s in states)
    seeds = [ctx.streams.episode_seed for ctx in plan.contexts]
    assert seeds[0] == c.seed and seeds[1] != c.seed
    log = plan.finish()
    assert [r.failure_id for r in log.injections] == ["F02", "F07"]
    assert all(r.activation_time_s is not None for r in log.injections)


def test_combinations_are_distinct_implemented_failures() -> None:
    from cnc_tending.failures.scenarios import SCENARIOS
    from cnc_tending.failures.taxonomy import FailureId
    from cnc_tending.phase8.failures import COMBINATIONS

    assert len(COMBINATIONS) == 4
    for first, second, _ in COMBINATIONS.values():
        assert first != second
        assert FailureId(first) in SCENARIOS and FailureId(second) in SCENARIOS


def test_during_recovery_waits_for_recovery_to_begin() -> None:
    c = _config(("F07", "medium", "default"), ("F14", "medium", "during-recovery"))
    plan = injector(c)
    assert isinstance(plan, MultipleFailureInjector) and plan.waiting == {1}
    cell, handler = build_cell(c, "tuned-v3")
    wrapped = plan.wrap_handler(handler)
    assert wrapped is not handler and wrapped.events() == handler.events()
    plan.attach(cell, c.part, c.seed)
    assert plan.plans[1].lifecycle.state is LifecycleState.ARMED
    plan._poll()
    assert plan.plans[1].lifecycle.state is LifecycleState.ARMED   # no recovery yet
    plan.recovery_began()
    plan._poll()
    assert plan.plans[1].lifecycle.state is not LifecycleState.ARMED
    log = plan.finish()
    assert log.injections[1].activation_time_s == plan.recovery_started_s


def test_a_waiting_failure_that_never_fires_is_recorded() -> None:
    import pytest

    with pytest.raises(ValueError):
        injector(_config(("F07", "medium", "during-recovery")))
    c = _config(("F07", "medium", "default"), ("F14", "medium", "during-recovery"))
    plan = injector(c)
    cell, _ = build_cell(c, "tuned-v3")
    plan.attach(cell, c.part, c.seed)
    log = plan.finish()
    assert log.injections[1].status == LifecycleState.NOT_TRIGGERED.value


def _record(**kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "exception": "", "success": True, "dropped": False,
        "terminal": {"category": "completed"}, "recovery_events": [],
        "failures": [["F04", "medium", "default"],
                     ["F05", "medium", "during-recovery"]],
        "activations": [{"failure_id": "F04", "activation_time_s": 5.0},
                        {"failure_id": "F05", "activation_time_s": None}]}
    base.update(kw)
    return base


def test_safety_audit_flags_every_broken_rule() -> None:
    from cnc_tending.phase8.failures import safety_audit

    assert safety_audit(_record()) == []
    assert safety_audit(_record(exception="LookupError")) == []
    assert "dropped part counted as success" in safety_audit(_record(dropped=True))
    many = [{"stage": "grasp", "action": f"a{i}", "result": {"start_s": 9.0}}
            for i in range(9)]
    found = safety_audit(_record(recovery_events=many))
    assert any("9 recovery actions >" in f for f in found)
    assert any("at grasp > 5" in f for f in found)
    same = [{"stage": "grasp", "action": "regrasp", "result": {"start_s": 9.0}}] * 4
    assert any("4 x regrasp" in f for f in safety_audit(_record(recovery_events=same)))
    refused = same[:3] + [{"stage": "grasp", "action": "regrasp", "result": None,
                           "rejected": ["regrasp budget exhausted (3 per episode)"]}]
    assert safety_audit(_record(recovery_events=refused)) == []   # budget held
    early = _record(activations=[{"failure_id": "F04", "activation_time_s": 5.0},
                                 {"failure_id": "F05", "activation_time_s": 6.0}],
                    recovery_events=[{"stage": "grasp", "action": "regrasp",
                                      "result": {"start_s": 8.0}}])
    assert any("before recovery began" in f for f in safety_audit(early))
    missing = _record(activations=[{"failure_id": "F04", "activation_time_s": 5.0}])
    assert any("ground truth" in f for f in safety_audit(missing))


def test_two_failure_episode_keeps_every_rule() -> None:
    """A physical two-failure episode, the second held for recovery: it
    fires once recovery of the first begins, the shared rules hold and
    the ground truth logs and scores both failures."""
    from cnc_tending.phase8 import runner
    from cnc_tending.phase8.failures import safety_audit
    from cnc_tending.phase8.runner import Episode

    c = _config(("F05", "medium", "default"), ("F14", "medium", "during-recovery"))
    record, _ = runner.execute(Episode(c, "tuned-v3"))
    assert record["exception"] == ""
    assert safety_audit(record) == []
    first, second = record["activations"]
    assert (first["failure_id"], second["failure_id"]) == ("F05", "F14")
    began = min(e["result"]["start_s"] for e in record["recovery_events"]
                if e.get("result"))
    assert second["activation_time_s"] >= began > first["activation_time_s"]
    assert not (record["success"] and record["dropped"])
    scored = record["failure"]["per_failure"]
    assert len(scored) == 2 and all("verdict" in f for f in scored)
