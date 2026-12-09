"""Contract tests for binding a corrected snapshot to a published database."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import publication  

CONFIG = '20261207150635'
BASE = '6d92239f381309df9d2d6f319e946dafdd8a0f70'
REVISION = 'a' * 40
TREE = 'b' * 40
SHA = 'c' * 64
PIXELS = 'd' * 64
REF = 'portrait-corrected-20261207'


def write_manifest(path: Path, revision: str | None = REVISION) -> bytes:
    data = {
        'format': publication.FORMAT,
        'snapshot': {
            'repository': publication.REPOSITORY,
            'ref': REF,
            'revision': revision,
            'tree': TREE,
        },
        'source': {'config': CONFIG, 'base_revision': BASE},
        'entries': {
            '15829': {
                'path': 'newseer/assets/art/ui/assets/pet/body/15829.png',
                'blob_sha1': 'e' * 40,
                'sha256': SHA,
                'pixels_sha256': PIXELS,
                'rule': 'official_legacy_shared_model',
            }
        },
    }
    content = json.dumps(data, indent=2, sort_keys=True).encode() + b'\n'
    path.write_bytes(content)
    return content


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / 'seerapi.sqlite3'
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE seerapi_metadata (key TEXT PRIMARY KEY, value TEXT)')
        conn.executemany(
            'INSERT INTO seerapi_metadata VALUES (?, ?)',
            [
                ('config_package_version', CONFIG),
                ('seerapi_schema_contract_version', '5'),
                ('portrait_asset_revision', REVISION),
                ('portrait_asset_manifest_sha256', 'placeholder'),
            ],
        )
        conn.execute(
            'CREATE TABLE render_asset_manifest (asset_kind TEXT, asset_key TEXT, '
            'available INTEGER, source TEXT)'
        )
        conn.execute(
            'CREATE TABLE pet_portrait_correction (display_id INTEGER PRIMARY KEY, '
            'replacement_sha256 TEXT, replacement_pixels_sha256 TEXT, rule TEXT)'
        )
    return path


def stamp_database(database: Path, manifest: Path) -> str:
    sha = publication.file_sha256(manifest)
    with sqlite3.connect(database) as conn:
        conn.execute(
            'UPDATE seerapi_metadata SET value = ? WHERE key = ?',
            (sha, 'portrait_asset_manifest_sha256'),
        )
    return sha


def test_build_index_identity(tmp_path: Path, database: Path) -> None:
    manifest = tmp_path / publication.MANIFEST_NAME
    content = write_manifest(manifest)
    expected_sha = hashlib.sha256(content).hexdigest()
    stamp_database(database, manifest)
    with sqlite3.connect(database) as conn:
        conn.execute(
            'INSERT INTO pet_portrait_correction VALUES (15829, ?, ?, ?)',
            (SHA, PIXELS, 'official_legacy_shared_model'),
        )
    sha = publication.file_sha256(database)
    index = json.loads(publication.build_index(database, sha, manifest))
    assert index['format'] == 'seer-portrait-index/1'
    assert index['publication'] == {
        'database_sha256': sha,
        'config_package_version': CONFIG,
    }
    assert index['snapshot'] == {
        'repository': publication.REPOSITORY,
        'ref': REF,
        'revision': REVISION,
        'tree': TREE,
    }
    assert index['manifest'] == {'name': 'portrait-assets.json', 'sha256': expected_sha}
    assert index['entries'] == 1
    assert publication.build_index(database, sha, manifest) == publication.build_index(
        database, sha, manifest
    )


def test_unverified_database_is_rejected(tmp_path: Path, database: Path) -> None:
    manifest = tmp_path / publication.MANIFEST_NAME
    write_manifest(manifest)
    stamp_database(database, manifest)
    with pytest.raises(ValueError, match='verified publication'):
        publication.build_index(database, '0' * 64, manifest)


def test_embedded_rows_must_match(tmp_path: Path, database: Path) -> None:
    manifest = tmp_path / publication.MANIFEST_NAME
    write_manifest(manifest)
    stamp_database(database, manifest)
    sha = publication.file_sha256(database)
    with pytest.raises(ValueError, match='Embedded portrait rows differ'):
        publication.build_index(database, sha, manifest)


def test_config_mismatch_is_rejected(tmp_path: Path, database: Path) -> None:
    manifest = tmp_path / publication.MANIFEST_NAME
    path = tmp_path / 'other.json'
    write_manifest(path)
    data = json.loads(path.read_bytes())
    data['source']['config'] = '20261204000000'
    path.write_bytes(json.dumps(data, indent=2, sort_keys=True).encode() + b'\n')
    stamp_database(database, path)
    with sqlite3.connect(database) as conn:
        conn.execute(
            'INSERT INTO pet_portrait_correction VALUES (15829, ?, ?, ?)',
            (SHA, PIXELS, 'official_legacy_shared_model'),
        )
    sha = publication.file_sha256(database)
    with pytest.raises(ValueError, match='config differ'):
        publication.build_index(database, sha, path)


def test_unstamped_manifest_is_rejected(tmp_path: Path) -> None:
    manifest = tmp_path / publication.MANIFEST_NAME
    write_manifest(manifest, revision=None)
    with pytest.raises(ValueError, match='snapshot commit identity'):
        publication.manifest_identity(manifest)
