"""The Phase 6C strategy experience store (item 32)."""

from dataclasses import replace
from pathlib import Path

import pytest
from v3_helpers import experience

from cnc_tending.memory.v3 import store


def test_build_load_fingerprint_and_partitions(tmp_path: Path) -> None:
    a = experience("carry", "brisk", partition="6c-population")
    b = experience("grip", "centred", partition="6c-population")
    dev = replace(experience("carry", "careful"), seed=6005, partition="6c-development",
                  experience_id="dev:carry")
    report = store.build([a, b, dev], tmp_path / "s.sqlite")
    assert report.entries == 3 and report.version == store.STORE_VERSION
    assert report.by_partition == {"6c-population": 2, "6c-development": 1}
    loaded = store.load(tmp_path / "s.sqlite")
    assert {e.experience_id for e in loaded} == {a.experience_id, b.experience_id,
                                                 "dev:carry"}
    assert loaded[0] == next(e for e in (a, b, dev)
                             if e.experience_id == loaded[0].experience_id)
    only = store.load(tmp_path / "s.sqlite", partitions=("6c-population",))
    assert len(only) == 2
    assert store.report(tmp_path / "s.sqlite").fingerprint == report.fingerprint
    with pytest.raises(FileExistsError):
        store.build([a], tmp_path / "s.sqlite")


@pytest.mark.parametrize(("seed", "partition"), [
    (6650, "6c-pilot"), (5100, "6c-population"), (6300, "6c-development")])
def test_pilot_reserved_and_mislabelled_experience_is_refused(
        tmp_path: Path, seed: int, partition: str) -> None:
    bad = replace(experience("carry", "brisk"), seed=seed, partition=partition)
    with pytest.raises(ValueError):
        store.build([bad], tmp_path / "s.sqlite")
    assert not (tmp_path / "s.sqlite").exists()


def test_payload_round_trip() -> None:
    a = experience("insertion", "staged")
    assert store.from_payload(dict(a.to_entry().payload)) == a
