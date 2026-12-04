"""Archive the original Phase 8 evaluation records, unchanged, with checksums.

Reads the record files named in docs/data/phase8_execution.json, checks each
against the digest recorded when the study was executed
(phase8.execution.digest), and writes gzip -9 -n copies to
docs/data/phase8_records/ with a manifest. Refuses to archive anything whose
digest does not match. Never runs a simulation; never edits a record.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from cnc_tending.phase8.execution import digest

OUT = Path("docs/data/phase8_records")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    runs = json.loads(Path("docs/data/phase8_execution.json").read_text())["runs"]
    files: dict[str, object] = {}
    for matrix, spec in runs.items():
        if "results" not in spec:
            continue
        source = Path(spec["results"])
        if digest(source) != spec["sha256"]:
            raise SystemExit(f"digest mismatch, not archived: {source}")
        paths = sorted(source.glob("*.jsonl")) if source.is_dir() else [source]
        for path in paths:
            raw = path.read_bytes()
            rel = path.relative_to("results/phase8")
            target = OUT / f"{rel}.gz"
            target.parent.mkdir(parents=True, exist_ok=True)
            packed = gzip.compress(raw, compresslevel=9, mtime=0)
            target.write_bytes(packed)
            files[str(rel)] = {
                "matrix": matrix, "records": len(raw.splitlines()),
                "bytes": len(raw), "sha256": sha(raw),
                "compressed": str(target), "compressed_sha256": sha(packed)}
    manifest = {
        "version": "phase8-records/1",
        "note": ("original Phase 8 evaluation records exactly as written by the "
                 "runner, verified against the execution digests in "
                 "phase8_execution.json before archiving; gzip -9, mtime 0; "
                 "frozen: never rewritten, analyses read them only"),
        "files": files}
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(len(files), "files archived")


if __name__ == "__main__":
    main()
