"""Option comparison runner and headroom analysis (Phase 6C)."""

from pathlib import Path

from cnc_tending.analysis.strategy_compare import headroom, load_matrix, table
from cnc_tending.memory.v3.provenance import PARTITIONS_6C


def test_declared_grip_matrix_uses_development_seeds_only() -> None:
    _, items = load_matrix(Path("experiments/strategy_grip_6c.json"))
    seeds = {i.seed for i in items}
    assert seeds <= set(PARTITIONS_6C["6c-development"])
    configurations = {i.configuration for i in items}
    assert len(configurations) == 12
    # Every configuration is run with every option (paired comparison).
    options = {i.option for i in items}
    assert len(items) == len(configurations) * len(options)


def rec(configuration: str, option: str, success: bool, time_s: float,
        local: bool = True, dropped: bool = False) -> dict:
    return {"configuration": configuration, "part": "billet", "variation": {},
            "choice": "grip", "option": option, "executed": True, "success": success,
            "cycle_time_s": time_s, "dropped": dropped, "terminal": {},
            "local": {"grip": {"success": local}}}


def test_headroom_counts_where_the_nominal_option_loses() -> None:
    records = [rec("a", "centred", True, 120), rec("a", "deep", True, 119.5),
               rec("b", "centred", False, 40), rec("b", "deep", True, 121),
               rec("c", "centred", True, 120), rec("c", "deep", True, 110),
               rec("d", "centred", True, 120, dropped=False),
               rec("d", "deep", False, 30, dropped=True)]
    result = headroom(records, "centred")
    assert result["configurations"] == 4
    assert result["nominal_loses"] == 2
    assert result["nominal_loses_completion"] == 1
    assert result["nominal_loses_time_only"] == 1
    summary = table(records)
    assert summary["grip:deep"]["unsafe"] == 1 and summary["grip:centred"][
        "completed"] == 3


def test_declared_carry_matrix_is_disjoint_from_the_grip_matrix() -> None:
    _, grip = load_matrix(Path("experiments/strategy_grip_6c.json"))
    _, carry = load_matrix(Path("experiments/strategy_carry_6c.json"))
    assert {i.seed for i in carry} <= set(PARTITIONS_6C["6c-development"])
    assert not {i.seed for i in grip} & {i.seed for i in carry}
    assert {i.choice for i in carry} == {"carry"}
    configurations = {i.configuration for i in carry}
    assert len(configurations) == 12
    assert len(carry) == 12 * 6


def test_post_fix_grip_run_reuses_the_pre_fix_configurations() -> None:
    _, before = load_matrix(Path("experiments/strategy_grip_6c.json"))
    _, after = load_matrix(Path("experiments/strategy_grip_6c_postfix.json"))
    assert {i.configuration for i in before} == {i.configuration for i in after}
    assert {i.variation for i in before} == {i.variation for i in after}
    assert {i.option for i in after} - {i.option for i in before} == {"yaw-aligned"}
    assert not {i.key for i in before} & {i.key for i in after}


def test_declared_insertion_matrix_varies_the_fixture_on_fresh_seeds() -> None:
    _, insertion = load_matrix(Path("experiments/strategy_insertion_6c.json"))
    earlier = set()
    for name in ("strategy_grip_6c", "strategy_carry_6c"):
        earlier |= {i.seed for i in load_matrix(Path(f"experiments/{name}.json"))[1]}
    seeds = {i.seed for i in insertion}
    assert seeds <= set(PARTITIONS_6C["6c-development"]) and not seeds & earlier
    assert len(insertion) == 12 * 11
    assert all(any(i.variation.fixture_offset_m) and i.variation.jaw_friction
               for i in insertion)


def test_engineering_matrix_runs_named_controllers_on_fresh_seeds() -> None:
    _, items = load_matrix(Path("experiments/strategy_engineering_6c.json"))
    earlier = set()
    for name in ("strategy_grip_6c", "strategy_carry_6c", "strategy_insertion_6c"):
        earlier |= {i.seed for i in load_matrix(Path(f"experiments/{name}.json"))[1]}
    assert not {i.seed for i in items} & earlier
    assert {i.selector for i in items} == {"nominal-v3", "conventional-v3",
                                           "reactive-v3"}
    assert len(items) == 18 * 3 and {i.choice for i in items} == {"controller"}


def test_paired_items_share_configuration_state() -> None:
    for name in ("strategy_grip_6c_postfix", "strategy_carry_6c",
                 "strategy_insertion_6c"):
        _, items = load_matrix(Path(f"experiments/{name}.json"))
        by: dict[str, set] = {}
        for i in items:
            by.setdefault(i.configuration, set()).add((i.seed, i.variation))
        assert all(len(v) == 1 for v in by.values()), name
