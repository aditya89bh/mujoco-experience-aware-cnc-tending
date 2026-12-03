"""The Phase 7 store is the frozen Phase 6C population store (item 04)."""

import shutil
from pathlib import Path

import pytest

from cnc_tending.evaluation import stores
from cnc_tending.evaluation.controllers import STORE_PATH
from cnc_tending.memory.v3 import store


def test_committed_store_is_the_frozen_one() -> None:
    assert STORE_PATH == str(stores.STORE)
    report = stores.verify()
    assert report["entries"] == 450 and report["by_partition"] == {"6c-population": 450}
    choices = {e.choice for e in store.load(stores.STORE)}
    assert choices == {"grip", "carry", "insertion"}


def test_reading_does_not_change_it() -> None:
    before = stores.file_digest(stores.STORE)
    store.load(stores.STORE)
    stores.verify()
    assert stores.file_digest(stores.STORE) == before


def test_a_changed_copy_is_refused(tmp_path: Path) -> None:
    copy = tmp_path / "s.sqlite"
    shutil.copy(stores.STORE, copy)
    with copy.open("ab") as stream:
        stream.write(b"\0")
    with pytest.raises(RuntimeError, match="not the frozen store"):
        stores.verify(copy)
