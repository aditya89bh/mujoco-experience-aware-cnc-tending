"""Shared setup for the Phase 6C strategy tests."""

from dataclasses import replace
from pathlib import Path

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.strategy.cell import Selector, StrategyCell, new_strategy_cell
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import new_cell


def model_data(part: str, seed: int, **workpiece: float) -> tuple[mujoco.MjModel,
                                                                  mujoco.MjData]:
    config = replace(load_config(Path("experiments") / f"{part}.json"), seed=seed)
    if workpiece:
        config = replace(config, workpiece=replace(config.workpiece, **workpiece))
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    return model, data


def strategy_cell(part: str = "billet", seed: int = 6001,
                  selector: Selector | None = None, **workpiece: float) -> StrategyCell:
    return new_strategy_cell(*model_data(part, seed, **workpiece), selector=selector)


def plain_cell(part: str = "billet", seed: int = 6001, **workpiece: float) -> CncCell:
    return new_cell(*model_data(part, seed, **workpiece))
