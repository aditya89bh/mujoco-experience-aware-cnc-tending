"""Shared helpers for failure scenario tests."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import Stage, StageHook, new_cell


def cell(part: str = "billet", seed: int = 0, machining_s: float = 1.0) -> CncCell:
    config = replace(load_config(Path("experiments") / f"{part}.json"), seed=seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    return new_cell(model, data, machining_s)


def armed(failure: FailureId, severity: Severity | None, part: str = "billet",
          seed: int = 0, **parameters: float
          ) -> tuple[CncCell, FailureInjector, tuple[StageHook, ...]]:
    """A fresh cell with one scenario attached (episode-start triggers fire)."""
    c = cell(part, seed)
    config = FailureScenarioConfig(failure, severity, dict(parameters))
    injector = FailureInjector([plan(config, part)])
    return c, injector, injector.attach(c, part, seed)


def enter(stage: Stage, c: CncCell, hooks: tuple[StageHook, ...]) -> None:
    for hook in hooks:
        hook(stage, c)
