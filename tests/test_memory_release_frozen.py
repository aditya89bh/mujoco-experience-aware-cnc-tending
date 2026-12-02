"""The Phase 6 memory controllers are frozen for Phase 7.

Phase 7 compares the controllers as released here. These tests pin the
controller and component versions, the default decision settings, the
external package version, and a digest of the memory decision code, so a
change cannot happen silently. If one is needed, record a new controller
version, re-run the Phase 6 validation, and update these values. The CLI
and package __init__ are excluded from the digest.
"""

import hashlib
from importlib.metadata import version
from pathlib import Path

from cnc_tending.memory import structured_policy
from cnc_tending.memory.features import FEATURE_VERSION
from cnc_tending.memory.hybrid import FUSION_VERSION, FUSION_WEIGHTS_V1, PHYSICAL_FLOOR
from cnc_tending.memory.hybrid_policy import HybridMemoryPolicy
from cnc_tending.memory.identity import SCHEMA_VERSION
from cnc_tending.memory.normalization import NORMALISATION_VERSION
from cnc_tending.memory.ranking import DISCOURAGE_BELOW
from cnc_tending.memory.semantic import LEXICAL_VERSION, TEXT_VERSION
from cnc_tending.memory.similarity import MIN_COVERAGE, WEIGHTS_VERSION
from cnc_tending.memory.structured_policy import MemorySettings, StructuredMemoryPolicy

RELEASE = "phase6-memory-v1"
MEMORY_SOURCE_SHA256 = (
    "e5aac2d3087be699fe25b81f5a58714ba483f4ce37b8ad7de95bc525d55e4419")
EXCLUDED = {"__init__.py", "cli.py"}


def memory_source_digest() -> str:
    package = Path(structured_policy.__file__).parent
    digest = hashlib.sha256()
    for path in sorted(package.glob("*.py")):
        if path.name not in EXCLUDED:
            digest.update(path.name.encode())
            digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def test_versions_are_the_released_ones() -> None:
    assert StructuredMemoryPolicy.version == "structured-memory-v1"
    assert HybridMemoryPolicy.version == "hybrid-memory-v1"
    assert (SCHEMA_VERSION, FEATURE_VERSION, NORMALISATION_VERSION, WEIGHTS_VERSION,
            TEXT_VERSION, LEXICAL_VERSION, FUSION_VERSION) == (
        "cnc-experience/1", "features/1", "physical-scales/1", "v1", "text/1",
        "lexical-tfidf/1", "fusion/1")
    assert version("robot-experience-memory") == "0.2.0"


def test_decision_settings_are_the_released_ones() -> None:
    assert MemorySettings() == MemorySettings(min_similarity=0.5, min_support=2.0,
                                              top_k=10, allow_cross_shape=False)
    assert (DISCOURAGE_BELOW, MIN_COVERAGE, PHYSICAL_FLOOR) == (0.35, 0.5, 0.3)
    assert FUSION_WEIGHTS_V1 == {"structured": 0.6, "lexical": 0.25, "tags": 0.15}


def test_memory_source_is_frozen() -> None:
    assert memory_source_digest() == MEMORY_SOURCE_SHA256, (
        f"memory code changed since {RELEASE}: record a new controller version")
