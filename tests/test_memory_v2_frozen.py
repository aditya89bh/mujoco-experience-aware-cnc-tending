"""Memory v2 is frozen as the Phase 6B release (structured-/hybrid-memory-v2).

The source of every memory.v2 module (including the v2r stale-evidence
remediation) and the calibrated retrieval
configuration used by the pilot are fixed here. Any change must become a
new version (v3) and be re-calibrated and re-piloted. Version 1 stays
frozen by test_memory_release_frozen.
"""

import hashlib
from pathlib import Path

from cnc_tending.memory import v2

V2_SOURCE_SHA256 = "51f137879b4ad563a7f95158119a6e002145b5aa5b7a4816bf58410050277676"
RETRIEVAL_V2_SHA256 = "0596e13563fdefccd1947eaeb3f2bc22b8471feaee6b61c0805b47afc18ccf10"


def test_memory_v2_source_is_frozen() -> None:
    digest = hashlib.sha256()
    for path in sorted(Path(v2.__file__).parent.glob("*.py")):
        if path.name == "__init__.py":
            continue
        digest.update(path.name.encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    assert digest.hexdigest() == V2_SOURCE_SHA256


def test_calibrated_retrieval_configuration_is_frozen() -> None:
    data = Path("docs/data/phase6b_retrieval_v2.json").read_bytes()
    assert hashlib.sha256(data).hexdigest() == RETRIEVAL_V2_SHA256
