import numpy as np
import pytest

from cnc_tending.phase8.observation import ACCURATE, Observer, observed_cell
from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.variations import PhysicalVariation, build_part


def _cell(observer: Observer) -> StrategyCell:
    model, data = build_part("billet", 7001, PhysicalVariation(yaw_deg=3.0))
    return observed_cell(model, data, 5.0, None, observer)


def test_accurate_observation_equals_the_simulator() -> None:
    cell = _cell(Observer(ACCURATE, 7001))
    assert ACCURATE.exact
    assert cell.context() == cell.true_context()
    view, true = cell.part_view(), cell.true_part_view()
    assert view.xy_m == true.xy_m and view.yaw_offset_deg == true.yaw_offset_deg


def test_observing_never_changes_the_simulation() -> None:
    cell = _cell(Observer(ACCURATE, 7001))
    before = (cell.data.qpos.copy(), cell.data.qvel.copy(), cell.data.time)
    for key in ("grip", "carry", "insertion"):
        cell.observation_key = key
        cell.context()
        cell.part_view()
    assert np.array_equal(before[0], cell.data.qpos)
    assert np.array_equal(before[1], cell.data.qvel) and before[2] == cell.data.time


def test_draws_depend_only_on_seed_and_key() -> None:
    a, b = Observer(ACCURATE, 7001), Observer(ACCURATE, 7001)
    for name, values in a.draw("grip").values.items():
        assert np.array_equal(values, b.draw("grip").values[name])
    if a.draw("grip").values:
        first = next(iter(a.draw("grip").values))
        assert not np.array_equal(a.draw("grip")[first], a.draw("carry")[first])
    with pytest.raises(KeyError):
        a.draw("grip")["no-such-channel"]
