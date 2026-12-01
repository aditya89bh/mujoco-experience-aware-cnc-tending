"""Failure injection engine attached to the real tending cycle."""

from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.engine import FailureInjector, PlannedInjection
from cnc_tending.failures.injector import Injection, InjectionContext
from cnc_tending.failures.records import InjectionRecord
from cnc_tending.failures.schema import Trigger
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import Stage, new_cell


def _cell() -> CncCell:
    config = replace(load_config(Path("experiments") / "billet.json"), seed=0)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    return new_cell(model, data, 0.5)


class Mark(Injection):
    """Records when it ran; overrides the part's friction while active."""

    def activate(self, ctx: InjectionContext) -> None:
        ctx.physics.override("geom_friction", "workpiece", (0.4, 0.1, 0.01))
        self.started = ctx.physics.time_s

    def step(self, ctx: InjectionContext) -> bool:
        return ctx.physics.time_s >= self.started + 0.1

    def restore(self, ctx: InjectionContext) -> None:
        ctx.physics.restore()


def test_stage_triggered_injection_runs_through_hooks_and_restores() -> None:
    cell = _cell()
    friction = cell.model.geom_friction.copy()
    mark = Mark(InjectionRecord("F07", "low", {"friction": 0.4}, {}))
    never = Mark(InjectionRecord("F07", "low", {"friction": 0.4}, {}))
    injector = FailureInjector([PlannedInjection.of(mark, Trigger.at_stage(
        Stage.ACQUIRE_WORKPIECE)), PlannedInjection.of(never, Trigger.at_time(1e6))])
    hooks = injector.attach(cell, "billet", 0)
    for stage in (Stage.INITIALISE, Stage.ACQUIRE_WORKPIECE):
        for hook in hooks:
            hook(stage, cell)
        for _ in range(100):
            cell.robot.arm.step()
    log = injector.finish("stopped")
    first, second = log.injections
    assert first.status == "completed" and first.activated
    assert second.status == "not_triggered" and not second.activated
    assert np.array_equal(cell.model.geom_friction, friction)
    assert injector.ctx is not None
    assert not any(h == injector._on_step for h in cell.robot.arm.step_hooks)
