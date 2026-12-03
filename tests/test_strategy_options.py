"""Alternative options per choice point (Phase 6C item 03)."""

import pytest

from cnc_tending.strategy.options import (
    CARRY_VARIATIONS,
    GRIP_VARIATIONS,
    INSERTION_VARIATIONS,
    grip_options,
    nominal_option,
    options,
)
from cnc_tending.strategy.parameters import NOMINAL


def test_every_declared_option_is_within_limits_and_named_once() -> None:
    for menu in (GRIP_VARIATIONS, CARRY_VARIATIONS, INSERTION_VARIATIONS):
        names = [n for n, _ in menu]
        assert len(names) == len(set(names))
        for _, parameters in menu:
            assert parameters.violations() == []


def test_first_option_is_the_validated_nominal() -> None:
    for choice in ("grip", "carry", "insertion"):
        assert nominal_option(choice).parameters == NOMINAL[choice]


def test_options_vary_one_parameter_at_a_time() -> None:
    for choice in ("carry", "insertion"):
        base = NOMINAL[choice].as_dict()
        for option in options(choice)[1:]:
            changed = [k for k, v in option.parameters.as_dict().items()
                       if base[k] != v]
            assert len(changed) == (2 if choice == "carry" else 1)
    base = NOMINAL["grip"].as_dict()
    for option in grip_options((0.07, 0.07, 0.07))[1:]:
        changed = [k for k, v in option.parameters.as_dict().items() if base[k] != v]
        assert len(changed) == 1


@pytest.mark.parametrize(("extents", "absent"), [
    ((0.07, 0.04, 0.07), {"offset-10mm", "offset+10mm"}),  # 40 mm face: no room
    ((0.07, 0.07, 0.025), {"deep"}),                       # low part: no deep grip
])
def test_geometrically_impossible_grips_are_not_offered(extents: tuple[float, ...],
                                                        absent: set[str]) -> None:
    names = {o.name for o in grip_options(extents)}
    assert not names & absent
    assert "centred" in names


def test_every_part_in_the_workcell_has_several_grips() -> None:
    for extents in ((0.07, 0.07, 0.07), (0.06, 0.06, 0.08), (0.07, 0.08, 0.06)):
        assert len(grip_options(extents)) == len(GRIP_VARIATIONS)
