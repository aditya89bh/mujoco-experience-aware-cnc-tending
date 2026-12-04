from cnc_tending.phase8 import baseline


def test_phase7_baseline_is_intact() -> None:
    found = baseline.verify(with_git=False)
    assert found["controllers"]["ok"]
    assert found["results"]["ok"]
    assert found["workpieces"]["ok"]
    assert found["partitions"]["ok"]
    assert found["store"]["entries"] == 450
    assert found["ok"]
