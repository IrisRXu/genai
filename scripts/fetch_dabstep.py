"""Fetch pinned public DABstep assets using stdlib; never overwrite changed files."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    root = ROOT / 'data/dabstep'
    manifest = json.loads((root / 'manifest.json').read_text())
    for asset in manifest['assets']:
        target = root / asset['path']
        if not target.exists():
            if args.verify_only:
                raise SystemExit(f'Missing {target}; run without --verify-only')
            target.parent.mkdir(parents=True, exist_ok=True)
            if 'source_url' in asset:
                with urlopen(asset['source_url'], timeout=120) as response:
                    payload = response.read()
            else:
                records = [json.loads(line) for line in (root / asset['derived_from']).read_text().splitlines() if line.strip()]
                keys = ('task_id', 'answer') if asset['path'].startswith('labels/') else ('task_id', 'question', 'guidelines', 'level')
                payload = ''.join(json.dumps({k: row[k] for k in keys}, ensure_ascii=False) + '\n' for row in records).encode()
            if hashlib.sha256(payload).hexdigest() != asset['sha256']:
                raise SystemExit(f'Upstream hash mismatch: {asset["path"]}')
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
                handle.write(payload)
                temp = handle.name
            os.replace(temp, target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != asset['sha256']:
            raise SystemExit(f'Local file differs: {target}; retained without overwriting')
        print(f'OK {asset["path"]}', flush=True)


if __name__ == '__main__':
    main()
