import json
from pathlib import Path

from cnc_tending.environment.io import load_config
from cnc_tending.phase8 import parts
from cnc_tending.phase8.runner import part_path


def test_new_designs_differ_from_every_evaluated_part() -> None:
    evaluated = {tuple(load_config(part_path(p)).workpiece.dimensions_m)
                 for p in parts.EVALUATED}
    for name in parts.DESIGNS:
        path = part_path(name)
        assert path.parent == Path("experiments/phase8_parts")
        w = load_config(path).workpiece
        assert tuple(w.dimensions_m) not in evaluated
        assert w.shape.value in parts.EVALUATED
        raw = json.loads(path.read_text())["workpiece"]
        z = raw["initial_position_m"][2]
        assert abs(z - (0.44 + w.dimensions_m[2] / 2)) < 1e-6   # resting on the tray


def test_new_designs_reach_controllers_through_the_same_channel() -> None:
    reference = parts.observed_keys("billet")
    for name in parts.DESIGNS:
        keys = parts.observed_keys(name)
        assert keys == reference
        assert not keys & set(parts.HIDDEN)


def test_compatibility_counts_neighbours_within_the_radius() -> None:
    from dataclasses import replace

    from cnc_tending.phase8.adaptive import frozen_store

    e = next(x for x in frozen_store() if x.choice == "grip")
    near = dict(e.context)
    far = {**e.context, "extent_x_m": float(e.context["extent_x_m"]) + 0.03}
    record = {"part": "p", "decisions": [{"choice": "grip", "context": near},
                                         {"choice": "grip", "context": far}]}
    found = parts.compatibility([record], [e, replace(e, experience_id="x")])
    assert found["p"]["grip"]["decisions_with_neighbours"] == 1
    assert found["p"]["grip"]["same_shape_experiences"] == 2
