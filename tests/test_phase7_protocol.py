"""Item 16: the evaluation protocol is frozen before any episode runs."""

import hashlib
from pathlib import Path


def test_protocol_unchanged_since_freeze() -> None:
    text = Path("docs/PHASE7_PROTOCOL.md").read_bytes().replace(b"\r\n", b"\n")
    recorded = Path("docs/data/phase7_protocol.sha256").read_text().strip()
    assert hashlib.sha256(text).hexdigest() == recorded


def test_protocol_has_every_section() -> None:
    text = Path("docs/PHASE7_PROTOCOL.md").read_text()
    for n, name in enumerate(["Research questions", "Practical improvement",
                              "Sample size", "Evaluation seeds", "Balance",
                              "Measures", "Analysis rules", "Execution", "Freeze"], 1):
        assert f"## {n}. {name}" in text
