"""Item 67: the reproduction instructions name real commands and files."""

import re
from pathlib import Path

from cnc_tending.evaluation.cli import main

DOC = Path("docs/PHASE7_REPRODUCE.md").read_text()


def test_every_command_is_a_real_subcommand() -> None:
    used = set(re.findall(r"cnc-phase7 (\w+)", DOC))
    assert used == {"run", "check", "reproduce", "analyse", "tables"}
    for name in used:
        try:
            main([name, "--help"])
        except SystemExit as stop:
            assert stop.code == 0


def test_every_committed_path_exists() -> None:
    pattern = r"(?:experiments|docs)/[\w./-]+\.(?:json|md|sqlite|gz)"
    paths = set(re.findall(pattern, DOC))
    assert paths
    missing = [p for p in paths if "$" not in p and not Path(p).exists()]
    assert missing == []
