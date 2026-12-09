"""Bind one verified corrected-portrait snapshot to a v5 database publication."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

from snapshot import require

INDEX_NAME = 'portrait-assets-index.json'
MANIFEST_NAME = 'portrait-assets.json'
FORMAT = 'seer-portrait-assets/1'
REPOSITORY = 'Murmansk-Seer/seer-unity-assets'
SHA1 = re.compile(r'[0-9a-f]{40}')
SHA256 = re.compile(r'[a-f0-9]{64}')
PACKAGE_VERSION = re.compile(r'[0-9]{14}')
REF = re.compile(r'[0-9a-f]{40}')


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(data)
    return hasher.hexdigest()


def database_config_version(database: Path) -> str:
    with sqlite3.connect(f'{database.resolve().as_uri()}?mode=ro', uri=True) as conn:
        metadata = dict(conn.execute('SELECT key, value FROM seerapi_metadata'))
    version = metadata.get('config_package_version', '')
    require(
        PACKAGE_VERSION.fullmatch(version) is not None
        and metadata.get('seerapi_schema_contract_version') == '5',
        'Expected a v5 database with an official ConfigPackage version',
    )
    return version


def database_version(database: Path, published_sha256: str) -> str:
    require(
        SHA256.fullmatch(published_sha256) is not None
        and file_sha256(database) == published_sha256,
        'Database is not the verified publication',
    )
    return database_config_version(database)


def manifest_identity(manifest: Path) -> dict:
    """Load and validate a published (revision-stamped) manifest."""
    require(manifest.is_file(), f'Missing published manifest: {manifest}')
    content = manifest.read_bytes()
    require(len(content) <= 32 * 1024 * 1024, 'Portrait manifest exceeds size limit')
    data = json.loads(content)
    require(data.get('format') == FORMAT, 'Unsupported portrait manifest format')
    snapshot = data.get('snapshot')
    require(
        type(snapshot) is dict
        and snapshot.get('repository') == REPOSITORY
        and SHA1.fullmatch(snapshot.get('revision') or '') is not None
        and isinstance(snapshot.get('ref'), str)
        and bool(snapshot['ref']),
        'Published manifest has no snapshot commit identity',
    )
    tree = snapshot.get('tree')
    require(
        tree is None or SHA1.fullmatch(tree) is not None, 'Invalid snapshot tree id'
    )
    source = data.get('source')
    require(
        type(source) is dict
        and PACKAGE_VERSION.fullmatch(source.get('config', '')) is not None
        and REF.fullmatch(source.get('base_revision', '')) is not None,
        'Published manifest has no frozen source identity',
    )
    entries = data.get('entries')
    require(type(entries) is dict and entries, 'Published manifest has no entries')
    for key, entry in entries.items():
        ident = int(key)
        require(key == str(ident) and ident > 0, f'Invalid display ID: {key!r}')
        require(
            type(entry) is dict
            and entry.get('path')
            == f'newseer/assets/art/ui/assets/pet/body/{ident}.png'
            and SHA1.fullmatch(entry.get('blob_sha1', '')) is not None
            and SHA256.fullmatch(entry.get('sha256', '')) is not None
            and SHA256.fullmatch(entry.get('pixels_sha256', '')) is not None
            and type(entry.get('rule')) is str
            and bool(entry['rule']),
            f'Invalid manifest entry for display ID {ident}',
        )
    return {
        'entries': entries,
        'revision': snapshot['revision'],
        'ref': snapshot['ref'],
        'tree': tree,
        'sha256': digest(content),
        'config': source['config'],
        'base_revision': source['base_revision'],
    }


def embedded_rows(database: Path) -> dict[int, tuple[str, str]]:
    with sqlite3.connect(f'{database.resolve().as_uri()}?mode=ro', uri=True) as conn:
        try:
            rows = conn.execute(
                'SELECT display_id, replacement_sha256, replacement_pixels_sha256 '
                'FROM pet_portrait_correction'
            ).fetchall()
        except sqlite3.OperationalError as error:
            raise ValueError('Database has no embedded portrait corrections') from error
    return {int(display): (sha, pixels) for display, sha, pixels in rows}


def build_index(database: Path, published_sha256: str, manifest: Path) -> bytes:
    identity = manifest_identity(manifest)
    version = database_version(database, published_sha256)
    require(identity['config'] == version, 'Snapshot config and database config differ')
    entries = identity['entries']
    expected = {
        int(key): (entry['sha256'], entry['pixels_sha256'])
        for key, entry in entries.items()
    }
    require(
        embedded_rows(database) == expected,
        'Embedded portrait rows differ from the snapshot manifest',
    )
    with sqlite3.connect(f'{database.resolve().as_uri()}?mode=ro', uri=True) as conn:
        metadata = dict(conn.execute('SELECT key, value FROM seerapi_metadata'))
    require(
        metadata.get('portrait_asset_revision') == identity['revision']
        and metadata.get('portrait_asset_manifest_sha256') == identity['sha256'],
        'Embedded snapshot identity differs from the published manifest',
    )
    result = {
        'format': 'seer-portrait-index/1',
        'publication': {
            'database_sha256': published_sha256,
            'config_package_version': version,
        },
        'snapshot': {
            'repository': REPOSITORY,
            'ref': identity['ref'],
            'revision': identity['revision'],
            'tree': identity['tree'],
        },
        'manifest': {'name': MANIFEST_NAME, 'sha256': identity['sha256']},
        'entries': len(entries),
    }
    return (json.dumps(result, indent=2, sort_keys=True) + '\n').encode('utf-8')


def require_release_url(value: str) -> str:
    url = urlsplit(value)
    require(
        url.scheme == 'https'
        and bool(url.hostname)
        and url.username is None
        and url.password is None
        and not url.query
        and not url.fragment
        and url.path.endswith('/' + MANIFEST_NAME),
        'Expected an HTTPS URL for the named manifest asset',
    )
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--database-sha256', required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--manifest-url', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    require_release_url(args.manifest_url)
    data = build_index(args.database, args.database_sha256, args.manifest)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / INDEX_NAME).write_bytes(data)


if __name__ == '__main__':
    main()
