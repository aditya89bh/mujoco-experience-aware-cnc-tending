import json
from pathlib import Path

from cnc_tending.memory.v3 import coverage, store
from cnc_tending.phase8.coverage import STORE


def test_recorded_coverage_matches_the_frozen_store() -> None:
    recorded = json.loads(Path("docs/data/phase8_coverage.json").read_text())
    assert recorded["store_cells"] == json.loads(json.dumps(
        coverage.cells(store.load(STORE))))
    assert recorded["uncovered_by_choice"] == {"carry": 9, "grip": 29,
                                               "insertion": 27}
    assert recorded["phase7_memory_reasons"]["grip"][
        "no alternative with enough independent evidence"] == 262
