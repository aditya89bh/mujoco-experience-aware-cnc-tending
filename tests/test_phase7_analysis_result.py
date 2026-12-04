"""Items 61-65: the committed analysis and result tables are exactly what
the committed code gives on the frozen records."""

import gzip
import json
import math
from pathlib import Path
from typing import Any

from cnc_tending.evaluation import analysis
from cnc_tending.evaluation.report import tables


def _records() -> list[dict[str, Any]]:
    manifest = json.loads(Path("docs/data/phase7_results_manifest.json").read_text())
    return [json.loads(line) for entry in manifest["files"].values()
            for line in gzip.decompress(Path(entry["compressed"]).read_bytes())
            .decode().splitlines()]


def _same(a: Any, b: Any) -> bool:
    """Equal, with floats compared to 1e-9 relative: Python 3.12 made
    ``sum`` of floats compensated, so 3.11 can differ in the last digit."""
    if isinstance(a, float) or isinstance(b, float):
        return (isinstance(a, (int, float)) and isinstance(b, (int, float))
                and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    return bool(a == b)


def test_float_tolerance_is_narrow() -> None:
    assert _same({"x": [0.1 + 0.2]}, {"x": [0.3]})
    assert not _same({"x": [0.3]}, {"x": [0.3001]})
    assert not _same({"x": 1}, {"y": 1})


def test_analysis_and_tables_regenerate_from_frozen_records() -> None:
    records = _records()
    committed = json.loads(Path("docs/data/phase7_analysis.json").read_text())
    assert _same(json.loads(json.dumps(analysis.full(records), default=str)), committed)
    assert tables(records, committed) == Path("docs/PHASE7_TABLES.md").read_text()
