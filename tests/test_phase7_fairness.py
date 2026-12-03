"""Recovery-enabled controllers have equivalent capabilities (item 06).

The four recovery-enabled controllers get the same recovery handler: the
reactive-v2 coordinator, policy and budget, so they have the same
recovery actions, eligibility checks, interlocks and limits. They also
get the same strategy cell, so they are offered, and may choose from,
the same validated options with the same parameters. Only the pick
differs.
"""

from dataclasses import asdict, replace

from cnc_tending.evaluation.cells import build_cell
from cnc_tending.evaluation.controllers import RECOVERY_ENABLED
from cnc_tending.recovery.budgets import RecoveryBudget
from cnc_tending.recovery.v2.coordinator import RecoveryControllerV2
from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.variations import sample


def test_same_recovery_for_every_recovery_enabled_controller() -> None:
    seen = set()
    for name in RECOVERY_ENABLED:
        _, handler = build_cell(name, "billet", 6011, sample(6011, (0.07, 0.07, 0.07)))
        assert isinstance(handler, RecoveryControllerV2)
        coordinator = handler.coordinator
        assert coordinator.budget == RecoveryBudget()
        seen.add((type(coordinator).__name__, type(coordinator.policy).__name__,
                  coordinator.policy.name, tuple(asdict(coordinator.budget).items())))
    assert len(seen) == 1


def test_same_validated_grip_options_offered_to_every_strategy_controller() -> None:
    variation = replace(sample(6011, (0.07, 0.07, 0.07)), yaw_deg=2.0)
    offered = set()
    for name in RECOVERY_ENABLED:
        cell, _ = build_cell(name, "billet", 6011, variation)
        assert isinstance(cell, StrategyCell)
        cell.choose("grip")
        d = cell.decisions[0]
        offered.add((tuple(d["offered"]), tuple(d["valid"]),
                     tuple(sorted(d["rejected"]))))
    assert len(offered) == 1
    (names, valid, _), = offered
    assert len(valid) >= 2 and "yaw-aligned" in valid
