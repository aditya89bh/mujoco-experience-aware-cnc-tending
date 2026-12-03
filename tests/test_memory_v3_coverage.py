"""Store coverage (Phase 6C item 33)."""

from v3_helpers import experience

from cnc_tending.memory.v3.coverage import cells, check, feature_ranges


def test_counts_independent_configurations_per_choice_shape_and_option() -> None:
    store = [experience("carry", "fast", configuration="billet|6201"),
             experience("carry", "fast", configuration="billet|6201", success=False),
             experience("carry", "fast", configuration="billet|6202"),
             experience("carry", "brisk"),
             experience("carry", "fast", shape="cylinder")]
    found = cells(store)
    assert found["carry|billet|fast"]["configurations"] == 2
    assert found["carry|billet|fast"]["episodes"] == 3
    assert found["carry|billet|fast"]["local_success"] == 2
    assert found["carry|cylinder|fast"]["configurations"] == 1
    result = check(store, ["carry|billet|fast", "carry|billet|careful"])
    assert result["sufficient"] == 0
    assert result["insufficient"] == ["carry|billet|careful", "carry|billet|fast"]


def test_feature_ranges_use_the_features_of_each_choice_point() -> None:
    store = [experience("grip", "centred", lift_slip_m=0.003),
             experience("carry", "brisk", lift_slip_m=0.0004),
             experience("carry", "brisk", lift_slip_m=0.0012)]
    ranges = feature_ranges(store)
    assert "lift_slip_m" not in ranges["grip|billet"]
    assert ranges["carry|billet"]["lift_slip_m"] == (0.0004, 0.0012)
