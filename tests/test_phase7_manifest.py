"""The system matches the committed Phase 7 freeze manifest (item 08)."""

import json

from cnc_tending.evaluation import manifest


def test_system_matches_the_freeze_manifest() -> None:
    manifest.check()


def test_manifest_names_the_five_controllers_and_the_store() -> None:
    data = json.loads(manifest.MANIFEST.read_text())
    assert set(data["controllers"]) == {"fixed", "tuned-v3", "memory-structured-v3",
                                        "memory-hybrid-v3", "memory-disabled-v3"}
    assert data["store"]["entries"] == 450
    assert data["primary_comparison"] == ["memory-hybrid-v3", "tuned-v3"]
