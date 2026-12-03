"""Alternative options per choice point (Phase 6C items 03 and 06)."""

import numpy as np
import pytest

from cnc_tending.strategy.contact import grip_geometry
from cnc_tending.strategy.options import (
    CARRY_VARIATIONS,
    GRIP_VARIATIONS,
    INSERTION_VARIATIONS,
    PartView,
    grip_options,
    grip_rejections,
    nominal_option,
    options,
)
from cnc_tending.strategy.parameters import NOMINAL

YAW_90 = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
BILLET = PartView("billet", (0.07, 0.07, 0.07), (-0.48, -0.18), np.eye(3),
                  (0.07, 0.07, 0.07))
CYLINDER = PartView("cylinder", (0.06, 0.06, 0.08), (-0.48, -0.18), np.eye(3),
                    (0.06, 0.06, 0.08))
# As spawned: turned 90 degrees, so its full-depth lobe points to world +y.
IRREGULAR = PartView("irregular", (0.08, 0.07, 0.06), (-0.48, -0.18), YAW_90,
                     (0.07, 0.08, 0.06))


def names(part: PartView) -> set[str]:
    return {o.name for o in grip_options(part)}


def test_every_declared_option_is_within_limits_and_named_once() -> None:
    for menu in (GRIP_VARIATIONS, CARRY_VARIATIONS, INSERTION_VARIATIONS):
        labels = [n for n, _ in menu]
        assert len(labels) == len(set(labels))
        for _, parameters in menu:
            assert parameters.violations() == []


def test_first_option_is_the_validated_nominal() -> None:
    for choice in ("grip", "carry", "insertion"):
        assert nominal_option(choice).parameters == NOMINAL[choice]
    assert grip_options(BILLET)[0].parameters == NOMINAL["grip"]


def test_options_vary_one_parameter_at_a_time() -> None:
    for choice in ("carry", "insertion"):
        base = NOMINAL[choice].as_dict()
        for option in options(choice)[1:]:
            changed = [k for k, v in option.parameters.as_dict().items()
                       if base[k] != v]
            assert len(changed) == (2 if choice == "carry" else 1) or (
                choice == "carry" and option.name.endswith("gentle")) or (
                option.name == "staged" and set(changed) == {"align_height_m",
                                                             "settle_s"})
    base = NOMINAL["grip"].as_dict()
    for option in grip_options(BILLET)[1:]:
        changed = [k for k, v in option.parameters.as_dict().items() if base[k] != v]
        assert len(changed) == 1


def test_grip_positions_follow_the_part_geometry() -> None:
    assert names(BILLET) == {n for n, _ in GRIP_VARIATIONS}
    assert "jaw gap" in grip_rejections(BILLET)["turned-90"]
    # Flat pads touch a cylinder on its tangent lines: only small offsets
    # keep that line on the 18 mm pads.
    assert {n for n in names(CYLINDER) if n.startswith("offset")} == {
        "offset-4mm", "offset+4mm"}
    # The irregular part is full depth only on its lobe side (+y as spawned).
    offsets = {n for n in names(IRREGULAR) if n.startswith("offset")}
    assert offsets == {"offset+4mm", "offset+8mm", "offset+16mm"}
    reasons = grip_rejections(IRREGULAR)
    assert "step" in reasons["offset-16mm"]
    assert "supported" in reasons["offset-8mm"]


def test_contact_widths_match_the_part_model() -> None:
    x = np.array((1.0, 0.0, 0.0))
    for part, width in ((BILLET, 0.07), (CYLINDER, 0.06), (IRREGULAR, 0.07)):
        g = grip_geometry(part.shape, part.dims_m, part.xy_m, part.rotation, x, 0.0)
        assert g.width_m == pytest.approx(width) and g.feasible()[0]


def test_a_low_part_gets_no_deep_grip() -> None:
    low = PartView("billet", (0.07, 0.07, 0.025), (-0.48, -0.18), np.eye(3),
                   (0.07, 0.07, 0.025))
    assert "deep" not in names(low) and "centred" in names(low)


def test_carry_levels_are_tied_to_validated_limits() -> None:
    from cnc_tending.manipulation.trajectory import HELD_LIMITS, MotionLimits
    from cnc_tending.recovery.transport import CAREFUL_LIMITS

    levels = {o.name: o.parameters for o in options("carry")}
    assert set(levels) == {"careful", "validated", "brisk", "fast", "brisk-gentle",
                           "fast-gentle"}
    careful, validated = levels["careful"], levels["validated"]
    assert careful.speed_m_s == CAREFUL_LIMITS.max_tcp_speed_m_s  # type: ignore[union-attr]
    assert validated.speed_m_s == HELD_LIMITS.max_tcp_speed_m_s  # type: ignore[union-attr]
    free = MotionLimits()
    speeds = [p.speed_m_s for p in levels.values()]  # type: ignore[union-attr]
    assert max(speeds) < 0.30 <= free.max_tcp_speed_m_s
