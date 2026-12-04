"""Read-only evidence checks; never run simulations or alter source records."""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sqlite3
import subprocess
from pathlib import Path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
    runs = json.loads(Path('docs/data/phase8_execution.json').read_text())['runs']
    evidence['phase8'] = [
        {'matrix': matrix, 'declared_records': spec.get('records'),
         'raw_path': spec['results'], 'present': Path(spec['results']).exists(),
         'recorded_sha256': spec.get('sha256'), 'historical_status': spec['status']}
        for matrix, spec in runs.items() if 'results' in spec]
    assets = Path('src/cnc_tending/models/franka')
    asset_manifest = json.loads((assets / 'ASSET_MANIFEST.json').read_text())
    evidence['assets'] = {'files': len(asset_manifest['files']), 'mismatches': [
        name for name, digest in asset_manifest['files'].items()
        if sha(assets / name) != digest]}
    stores = []
    for path in sorted(Path('docs/data').glob('*.sqlite')):
        with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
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
    evidence['raw_search_scope'] = 'repository checkout; ignored results/phase8 absent'
    print(json.dumps(evidence, indent=2))


if __name__ == '__main__':
    main()
