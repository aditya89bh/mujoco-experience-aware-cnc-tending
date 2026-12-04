"""Read-only evidence checks; never run simulations or alter source records.

Run from the repository root: python tools/release/check_evidence.py
"""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def phase8_archive() -> dict[str, object]:
    """Check the archived Phase 8 records and regenerate their analyses.

    Each archived file is decompressed to a temporary directory; its bytes
    must match the manifest, each run's files must reproduce the digest
    recorded at execution time, and the reported analysis of each
    experiment must be regenerated identically from them.
    """
    import tempfile

    from cnc_tending.evaluation.runner import read_records
    from cnc_tending.phase8 import report, sequences
    from cnc_tending.phase8.execution import digest

    manifest = json.loads(Path('docs/data/phase8_records/MANIFEST.json').read_text())
    runs = json.loads(Path('docs/data/phase8_execution.json').read_text())['runs']
    files = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, spec in manifest['files'].items():
            packed = Path(spec['compressed']).read_bytes()
            raw = gzip.decompress(packed)
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(raw)
            files.append({'file': name, 'records': len(raw.splitlines()),
                          'compressed_ok': hashlib.sha256(packed).hexdigest()
                          == spec['compressed_sha256'],
                          'raw_ok': hashlib.sha256(raw).hexdigest() == spec['sha256']})
        execution = [{'results': spec['results'], 'records': spec['records'],
                      'digest_ok': digest(root / Path(spec['results']).relative_to(
                          'results/phase8')) == spec['sha256']}
                     for spec in runs.values() if 'results' in spec]
        analyses = []
        for name in report.EXPERIMENTS:
            source = root / (name if name == 'degradation' else f'{name}.jsonl')
            records = (sequences.records(source) if source.is_dir()
                       else read_records(source))
            found = report.EXPERIMENTS[name](records)
            text = json.dumps(found, indent=1, default=str) + '\n'
            committed = Path(f'docs/data/phase8_results_{name}.json').read_text()
            analyses.append({'experiment': name, 'identical': text == committed})
    return {'files': files, 'execution_digests': execution,
            'regenerated_analyses': analyses}


def main() -> None:
    evidence: dict[str, object] = {}
    manifest = json.loads(Path('docs/data/phase7_results_manifest.json').read_text())
    phase7 = []
    for name, spec in manifest['files'].items():
        path = Path(spec['compressed'])
        raw = gzip.decompress(path.read_bytes())
        phase7.append({'file': name, 'records': len(raw.splitlines()),
                       'compressed_ok': sha(path) == spec['compressed_sha256'],
                       'raw_ok': hashlib.sha256(raw).hexdigest() == spec['sha256'],
                       'matrix_ok': sha(Path(spec['matrix'])) == spec['matrix_sha256']})
    evidence['phase7'] = phase7
    evidence['phase8'] = phase8_archive()
    assets = Path('src/cnc_tending/models/franka')
    asset_manifest = json.loads((assets / 'ASSET_MANIFEST.json').read_text())
    evidence['assets'] = {'files': len(asset_manifest['files']), 'mismatches': [
        name for name, digest in asset_manifest['files'].items()
        if sha(assets / name) != digest]}
    stores = []
    for path in sorted(Path('docs/data').glob('*.sqlite')):
        # closing(): a sqlite3 connection's own context manager does not close it.
        uri = path.resolve().as_uri() + '?mode=ro'
        with closing(sqlite3.connect(uri, uri=True)) as db:
            check = db.execute('PRAGMA integrity_check').fetchall()
        stores.append({'file': str(path), 'sha256': sha(path),
                       'integrity': [row[0] for row in check]})
    evidence['sqlite'] = stores
    media = []
    for path in sorted(Path('docs/media').glob('*.mp4')):
        item: dict[str, object] = {'file': str(path), 'bytes': path.stat().st_size,
                                   'sha256': sha(path)}
        if shutil.which('ffprobe'):
            result = subprocess.run([
                'ffprobe', '-v', 'error', '-show_entries',
                'format=duration:stream=codec_name,width,height,r_frame_rate',
                '-of', 'json', str(path)], capture_output=True, text=True, check=True)
            item['metadata'] = json.loads(result.stdout)
        media.append(item)
    evidence['media'] = media
    print(json.dumps(evidence, indent=2))


if __name__ == '__main__':
    main()
