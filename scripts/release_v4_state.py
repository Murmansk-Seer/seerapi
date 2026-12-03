"""Keep the v4 checkpoint separate and reject incompatible release snapshots."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile


def verify(path: Path) -> None:
    if not path.is_file():
        raise ValueError('snapshot is missing')
    with sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True) as conn:
        if conn.execute('PRAGMA quick_check').fetchone() != ('ok',):
            raise ValueError('invalid snapshot')
        row = conn.execute(
            "SELECT value FROM seerapi_metadata WHERE key='seerapi_schema_contract_version'"
        ).fetchone()
        if row != ('4',):
            raise ValueError(f'incompatible snapshot contract: {row!r}')


def select(root: Path, saved: Path) -> None:
    if saved.exists():
        raise ValueError('checkpoint already selected')
    root.mkdir(exist_ok=True)
    root.rename(saved)
    namespace = saved / 'v4'
    if namespace.exists() and not namespace.is_dir():
        raise ValueError('invalid v4 checkpoint namespace')
    if namespace.is_dir():
        shutil.copytree(namespace, root)
    else:
        root.mkdir()
        # Carry official notice history, not the legacy data publication checkpoint.
        maintenance = saved / 'maintenance-cycle.json'
        if maintenance.is_file():
            shutil.copyfile(maintenance, root / maintenance.name)


def merge(root: Path, saved: Path) -> None:
    if not saved.is_dir() or (root / 'v4').exists():
        raise ValueError('invalid selected checkpoint')
    namespace = saved / 'v4'
    if namespace.exists():
        shutil.rmtree(namespace)
    root.rename(namespace)
    saved.rename(root)


def download_previous(path: Path, repository: str) -> None:
    tag = 'seerapi-data-v4'
    result = subprocess.run(
        ['gh', 'api', f'repos/{repository}/releases/tags/{tag}'],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        if 'HTTP 404' in result.stderr:
            path.unlink(missing_ok=True)
            return
        raise RuntimeError(f'cannot inspect v4 release: {result.stderr}')
    names = {item['name'] for item in json.loads(result.stdout)['assets']}
    required = {
        'seerapi-data.sqlite',
        'seerapi-data.sqlite.sha256',
        'seerapi-v4-verified.sha256',
    }
    if not required <= names:
        raise ValueError(
            'v4 release exists but its data, checksum or verification is missing'
        )
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run(
            [
                'gh',
                'release',
                'download',
                tag,
                '--repo',
                repository,
                '--pattern',
                'seerapi-data.sqlite*',
                '--pattern',
                'seerapi-v4-verified.sha256',
                '--dir',
                directory,
            ],
            check=True,
        )
        database = Path(directory) / 'seerapi-data.sqlite'
        manifest = (Path(directory) / 'seerapi-data.sqlite.sha256').read_bytes()
        verified = (Path(directory) / 'seerapi-v4-verified.sha256').read_bytes()
        if manifest != verified:
            raise ValueError('v4 published database is not the last verified release')
        checksum = manifest.decode('ascii').split()
        digest = hashlib.sha256(database.read_bytes()).hexdigest()
        if len(checksum) != 2 or checksum != [digest, 'seerapi-data.sqlite']:
            raise ValueError('v4 release checksum mismatch')
        verify(database)
        shutil.copyfile(database, path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=('select', 'merge', 'verify', 'download'))
    parser.add_argument('snapshot', nargs='?', type=Path)
    args = parser.parse_args()
    if args.operation in {'verify', 'download'}:
        if args.snapshot is None:
            parser.error('operation requires a snapshot')
        if args.operation == 'verify':
            verify(args.snapshot)
        else:
            download_previous(args.snapshot, os.environ['GITHUB_REPOSITORY'])
    else:
        root = Path('.build-state')
        saved = Path(os.environ['RUNNER_TEMP']) / 'seerapi-v4-checkpoint'
        (select if args.operation == 'select' else merge)(root, saved)


if __name__ == '__main__':
    main()
