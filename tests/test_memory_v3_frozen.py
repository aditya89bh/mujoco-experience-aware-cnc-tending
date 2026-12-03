"""The Phase 6C memory selectors are frozen for Phase 7 (item 40).

``memory-structured-v3``, ``memory-hybrid-v3`` and ``memory-disabled-v3``
are the ``memory.v3`` package (experience, retrieval, comparison,
selector revision 2, store and coverage) as run in the Phase 6C pilot
(frozen copy of commit 9126d88). Any change must be versioned (v4). The
population store's fingerprint is recorded in docs/PHASE6C_PILOT.md and
checked here when the store is present.
"""

import hashlib
from pathlib import Path

import pytest

from cnc_tending.memory import v3
from cnc_tending.memory.v3 import selector, store
from cnc_tending.memory.v3.retrieval import RETRIEVAL_VERSION

MEMORY_V3_SOURCE_SHA256 = (
    "a770f97c3c54f9cea84ad9fce038d763a606038837c52ccbbfde6c74fb1dba8c")
STORE = Path("results/strategy/store-population-1.sqlite")
STORE_FINGERPRINT = "f1e01a1e2c7cf05635151e61947f5fb561fd465915cea0f96a4ba6583743bf9d"


def test_memory_v3_source_is_frozen() -> None:
    digest = hashlib.sha256()
    for path in sorted(Path(v3.__file__).parent.glob("*.py")):
        if path.name == "__init__.py":
            continue
        digest.update(path.name.encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    assert digest.hexdigest() == MEMORY_V3_SOURCE_SHA256


def test_memory_v3_versions() -> None:
    assert selector.SELECTOR_VERSION == "memory-selector-v3/2"
    assert RETRIEVAL_VERSION == "strategy-retrieval/2"
    assert store.STORE_VERSION == "strategy-store/1"


@pytest.mark.skipif(not STORE.exists(), reason="population store not built here")
def test_population_store_fingerprint() -> None:
    report = store.report(STORE)
    assert report.fingerprint == STORE_FINGERPRINT
    assert report.entries == 450
    assert report.by_partition == {"6c-population": 450}
