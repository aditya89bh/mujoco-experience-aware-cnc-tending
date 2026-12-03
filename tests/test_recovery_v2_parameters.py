"""v2 parameter grid: the intermediate re-entry height, physically."""

from memory_helpers import context

from cnc_tending.analysis.paired_exploration import run_planned
from cnc_tending.memory.v2.schedule import Planned
from cnc_tending.recovery.reactive import ReactivePolicy, variant
from cnc_tending.recovery.v2.parameters import PARAMETER_BOUNDS_V2, with_raise_grid

MID = "replan(mode=reroute,raise_m=0.075)"


def test_grid_inserts_heights_in_order() -> None:
    offered = with_raise_grid(context(), ReactivePolicy().propose(context()))
    names = [variant(p) for p in offered]
    assert names[:3] == ["replan(mode=reroute,raise_m=0.05)", MID,
                         "replan(mode=reroute,raise_m=0.1)"]
    assert names[-1] == "escalate()"
    assert PARAMETER_BOUNDS_V2["raise_m"] == (0.05, 0.1)


def test_intermediate_height_recovers_the_blocked_entry_physically() -> None:
    from cnc_tending.recovery.v2.parameters import reroute

    class Grid(ReactivePolicy):
        def propose(self, ctx):  # type: ignore[no-untyped-def]
            return with_raise_grid(ctx, super().propose(ctx))

    record = run_planned(Planned("F08", "high", "billet", 3002, MID), "dev-test",
                         base=Grid())
    first = next(e for e in record["recovery_events"] if e["result"])
    assert first["variant"] == MID and first["result"]["status"] == "verified"
    assert reroute(0.075).parameters["raise_m"] == 0.075
