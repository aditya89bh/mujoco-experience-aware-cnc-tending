from cnc_tending.phase8 import budget


def test_programme_fits_the_cap() -> None:
    t = budget.totals()
    assert t["total"] <= budget.CAP_EPISODES
    assert set(budget.PRIORITY) <= set(t)
    assert budget.hours(t["total"]) < 9
