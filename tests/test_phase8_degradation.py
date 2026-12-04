import numpy as np
import pytest

from cnc_tending.phase8 import degradation
from cnc_tending.phase8.runner import Configuration, build_model
from cnc_tending.strategy.variations import PhysicalVariation


def _model(**wear: float):  # type: ignore[no-untyped-def]
    c = Configuration("t", "dev", 0, "billet", 7031, PhysicalVariation(friction=0.8),
                      wear=tuple(sorted(wear.items())))
    return build_model(c)[0]


def test_unworn_pads_have_the_frozen_contact_parameters() -> None:
    new, worn0 = _model(), _model(pad_friction=1.0)
    part = new.geom("workpiece").id
    for g in degradation.pad_geoms(worn0):
        assert np.allclose(worn0.geom_friction[g], new.geom_friction[part])
        assert worn0.geom_condim[g] == new.geom_condim[part]
        assert np.allclose(worn0.geom_solref[g], new.geom_solref[part])
        assert np.allclose(worn0.geom_solimp[g], new.geom_solimp[part])
        assert worn0.geom_priority[g] == 1


def test_worn_pads_grip_less() -> None:
    worn = _model(pad_friction=0.45)
    g = degradation.pad_geoms(worn)[0]
    assert worn.geom_friction[g][0] == pytest.approx(0.8 * 0.45)
    assert worn.geom_priority[g] > worn.geom_priority[worn.geom("workpiece").id]


def test_equipment_wear_stays_in_validated_ranges() -> None:
    from cnc_tending.phase8.runner import workcell

    for step in degradation.schedule("equipment-wear"):
        c = Configuration("t", "dev", 0, "billet", 7031, PhysicalVariation.none(),
                          wear=tuple(sorted(step.items())))
        config = workcell(c)                 # validation raises if out of range
        assert config.gripper.force_n == pytest.approx(20.0 * step["gripper_force"])
        assert config.fixture.clamp_force_n == pytest.approx(
            200.0 * step["clamp_force"])
    last = degradation.schedule("equipment-wear")[-1]
    assert last == {"gripper_force": 0.75, "clamp_force": 0.5, "fixture_drift_m": 0.006}
