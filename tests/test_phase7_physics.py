"""Every Phase 7 controller runs the same physics (item 05).

For one configuration, the five controllers' cells are built from the
same compiled model: same timestep, solver options, robot, CNC, vise,
workpiece, masses, friction and actuator limits. The workpiece
configurations they load are frozen by digest.
"""

import hashlib
from pathlib import Path

import pytest

from cnc_tending.evaluation.cells import MACHINING_S, build_cell, model_digest
from cnc_tending.evaluation.controllers import CONTROLLERS
from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.variations import sample, with_fixture

PARTS = ("billet", "cylinder", "irregular")
WORKPIECE_CONFIG_SHA256 = {"billet": "bbd22444aca6867b", "cylinder": "d53dd09805d245e7",
                           "irregular": "db0d19b7e6f8013f"}


@pytest.mark.parametrize("part", ["billet", "irregular"])
def test_same_compiled_model_for_every_controller(part: str) -> None:
    from cnc_tending.environment.io import load_config

    dims = load_config(Path("experiments") / f"{part}.json").workpiece.dimensions_m
    variation = with_fixture(sample(6123, dims), 6123)
    found = {}
    for name in CONTROLLERS:
        cell, handler = build_cell(name, part, 6123, variation)
        assert cell.machine.settings.machining_duration_s == MACHINING_S
        assert isinstance(cell, StrategyCell) == (name != "fixed")
        assert (handler is None) == (name == "fixed")
        found[name] = (model_digest(cell.model), cell.expected_rotation.tobytes())
    assert len(set(found.values())) == 1


def test_workpiece_configurations_are_frozen() -> None:
    digests = {p: hashlib.sha256((Path("experiments") / f"{p}.json").read_bytes())
               .hexdigest()[:16] for p in PARTS}
    assert digests == WORKPIECE_CONFIG_SHA256

