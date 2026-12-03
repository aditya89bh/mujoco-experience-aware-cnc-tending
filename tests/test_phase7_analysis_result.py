"""Items 61-65: the committed analysis and result tables are exactly what
the committed code gives on the frozen records."""

import gzip
import json
from pathlib import Path
from typing import Any

from cnc_tending.evaluation import analysis
from cnc_tending.evaluation.report import tables


def _records() -> list[dict[str, Any]]:
    manifest = json.loads(Path("docs/data/phase7_results_manifest.json").read_text())
    return [json.loads(line) for entry in manifest["files"].values()
            for line in gzip.decompress(Path(entry["compressed"]).read_bytes())
            .decode().splitlines()]


def test_analysis_and_tables_regenerate_from_frozen_records() -> None:
    records = _records()
    committed = json.loads(Path("docs/data/phase7_analysis.json").read_text())
    assert json.loads(json.dumps(analysis.full(records), default=str)) == committed
    assert tables(records, committed) == Path("docs/PHASE7_TABLES.md").read_text()
