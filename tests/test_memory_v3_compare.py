"""Outcome comparison between offered options (Phase 6C item 26)."""

import math

from v3_helpers import CONTEXT, experience, option

from cnc_tending.memory.v3.compare import compare, summarise
from cnc_tending.memory.v3.retrieval import retrieve, retrieve_all


def evidence(store, name: str):  # noqa: ANN001, ANN201
    return summarise(name, retrieve(store, "carry", option("carry", name), CONTEXT))


def test_no_evidence_gives_a_low_bound_and_no_rates() -> None:
    e = evidence([], "brisk")
    assert e.support == 0 and e.configurations == 0 and math.isnan(e.success)
    assert e.lower_bound < 0.2


def test_repeats_of_one_configuration_are_one_unit() -> None:
    repeated = [experience("carry", "brisk", configuration="billet|6201")
                for _ in range(6)]
    spread = [experience("carry", "brisk") for _ in range(3)]
    a, b = evidence(repeated, "brisk"), evidence(spread, "brisk")
    assert (a.support, a.configurations) == (6, 1)
    assert (b.support, b.configurations) == (3, 3)
    assert b.lower_bound > a.lower_bound           # three units beat one


def test_rates_times_and_unsafe_outcomes() -> None:
    store = [experience("carry", "brisk", time_s=110.0),
             experience("carry", "brisk", time_s=112.0),
             experience("carry", "brisk", success=False),
             experience("carry", "validated", time_s=120.0)]
    store[2] = store[2].__class__(**{**store[2].__dict__, "dropped": True})
    result = compare(retrieve_all(store, "carry",
                                  [option("carry", n) for n in ("brisk", "validated")],
                                  CONTEXT))
    brisk = result["brisk"]
    assert math.isclose(brisk.success, 2 / 3) and brisk.unsafe == 1
    assert math.isclose(brisk.mean_time_s, 111.0)
    assert result["validated"].configurations == 1


def test_dissimilar_evidence_counts_less() -> None:
    near = [experience("carry", "brisk") for _ in range(3)]
    farther = [experience("carry", "brisk", lift_slip_m=0.0006 + 0.0008)
               for _ in range(3)]
    assert evidence(near, "brisk").lower_bound > evidence(farther, "brisk").lower_bound
