"""Item 55: the launch manifest matches the code, matrices and store."""

import json
from pathlib import Path

from cnc_tending.evaluation.launch import LAUNCH, check


def test_launch_manifest_matches() -> None:
    assert check() == []
    data = json.loads(LAUNCH.read_text())
    assert data["declared"]["phase7-a"]["episodes"] == 780
    assert data["declared"]["phase7-b"]["episodes"] == 720
    assert len(data["code_commit"]) == 40
    assert data["store"]["entries"] == 450
    assert Path(data["declared"]["phase7-a"]["matrix"]).exists()
