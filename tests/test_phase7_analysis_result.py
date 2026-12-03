"""Item 61: the committed analysis is exactly what the committed analysis
code gives on the frozen records."""

import gzip
import json
from pathlib import Path

from cnc_tending.evaluation import analysis


def test_analysis_regenerates_from_frozen_records() -> None:
    manifest = json.loads(Path("docs/data/phase7_results_manifest.json").read_text())
    records = [json.loads(line) for entry in manifest["files"].values()
               for line in gzip.decompress(Path(entry["compressed"]).read_bytes())
               .decode().splitlines()]
    again = json.loads(json.dumps(analysis.full(records), default=str))
    assert again == json.loads(Path("docs/data/phase7_analysis.json").read_text())
