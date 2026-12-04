"""Item 36: the second workcell."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from cnc_tending.phase8 import runner, workcell
from cnc_tending.phase8.runner import Configuration
from cnc_tending.strategy.variations import PhysicalVariation


def _config(layout: str) -> Configuration:
    return Configuration("t", "dev", 0, "billet", 7031, PhysicalVariation.none(),
                         layout=layout)


def test_cell_b_moves_robot_and_vise_within_validated_regions() -> None:
    a = runner.workcell(_config("standard"))
    b = runner.workcell(_config("cell-b"))
    assert b.robot_base_m == (-0.22, -0.44, 0.43) != a.robot_base_m
    assert b.fixture.offset_m == pytest.approx((a.fixture.offset_m[0] + 0.015,
                                                a.fixture.offset_m[1] - 0.010))
    assert replace(b, robot_base_m=a.robot_base_m,
                   fixture=a.fixture) == a        # nothing else differs
    model, _ = runner.build_model(_config("cell-b"))
    assert np.allclose(model.body("link0").pos, (-0.22, -0.44, 0.43))


def test_out_of_region_layout_is_refused() -> None:
    workcell.LAYOUTS["bad"] = {"robot_base_m": (-0.5, -0.37, 0.43)}
    try:
        with pytest.raises(ValueError):
            runner.workcell(_config("bad"))
    finally:
        del workcell.LAYOUTS["bad"]
