"""No-failure control mode: the injection framework leaves nominal runs unchanged."""

from dataclasses import asdict, replace
from pathlib import Path

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.engine import (
    FailureInjector,
    PlannedInjection,
    run_injected_cycle,
)
from cnc_tending.failures.injector import Injection, InjectionContext
from cnc_tending.failures.records import InjectionRecord
from cnc_tending.failures.schema import Trigger
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import CycleEpisode, new_cell, run_cycle


def _cell() -> CncCell:
    config = replace(load_config(Path("experiments") / "billet.json"), seed=0)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    return new_cell(model, data, 1.0)


class Unreachable(Injection):
    def activate(self, ctx: InjectionContext) -> None:
        raise AssertionError("must never activate")


def _comparable(episode: CycleEpisode) -> dict[str, object]:
    record: dict[str, object] = asdict(episode)
    record.pop("wall_time_s")
    return record


def test_disabled_injector_attaches_nothing() -> None:
    cell = _cell()
    hooks = list(cell.robot.arm.step_hooks)
    injector = FailureInjector.disabled()
    assert injector.attach(cell, "billet", 0) == ()
    assert cell.robot.arm.step_hooks == hooks
    assert injector.finish().injections == []


def test_armed_but_untriggered_framework_reproduces_the_nominal_cycle() -> None:
    # Nominal control: the full hook machinery (event detection every step,
    # stage notifications) runs, but no injection fires. The episode must
    # match a plain run exactly, so the framework itself perturbs nothing.
    baseline = run_cycle(_cell(), "billet", 0)
    plan = PlannedInjection.of(
        Unreachable(InjectionRecord(FailureId.F16, "high", {"pause_s": 1000.0}, {})),
        Trigger.at_time(1e6))
    episode, log = run_injected_cycle(_cell(), "billet", 0, FailureInjector([plan]))
    assert baseline.success and episode.success
    assert _comparable(episode) == _comparable(baseline)
    assert log.injections[0].status == "not_triggered"
    assert log.episode_outcome == "success"
