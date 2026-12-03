"""Retrieval of strategy experience by exact parameters (Phase 6C item 25)."""

from dataclasses import replace

from v3_helpers import CONTEXT, experience, option

from cnc_tending.memory.v3.retrieval import parameter_key, retrieve, retrieve_all
from cnc_tending.strategy.parameters import ActionOption


def test_matches_parameters_not_names() -> None:
    brisk = experience("carry", "brisk")
    renamed = replace(brisk, option=ActionOption("quick", brisk.option.parameters))
    other = experience("carry", "fast")
    found = retrieve([brisk, renamed, other], "carry", option("carry", "brisk"),
                     CONTEXT)
    assert {n.experience.option.name for n in found} == {"brisk", "quick"}
    assert parameter_key(brisk.option) == parameter_key(renamed.option)


def test_same_shape_and_choice_only_weighted_by_measured_similarity() -> None:
    near = experience("carry", "brisk", lift_slip_m=0.0007)
    far = experience("carry", "brisk", lift_slip_m=0.0030)       # 4.8 scales away
    cylinder = experience("carry", "brisk", shape="cylinder")
    grip = experience("grip", "centred")
    found = retrieve([far, cylinder, grip, near], "carry", option("carry", "brisk"),
                     CONTEXT)
    assert [n.experience for n in found] == [near]
    assert 0.5 < found[0].weight <= 1.0


def test_grip_evidence_ignores_measurements_made_after_the_grip() -> None:
    a = experience("grip", "tilt-25", lift_slip_m=0.004, finger_force_n=20.0)
    found = retrieve([a], "grip", option("grip", "tilt-25"), CONTEXT)
    assert len(found) == 1 and found[0].weight == 1.0


def test_evidence_per_offered_option() -> None:
    store = [experience("carry", "brisk"), experience("carry", "brisk"),
             experience("carry", "validated")]
    offered = [option("carry", n) for n in ("validated", "brisk", "careful")]
    evidence = retrieve_all(store, "carry", offered, CONTEXT)
    assert {k: len(v) for k, v in evidence.items()} == {"validated": 1, "brisk": 2,
                                                        "careful": 0}
