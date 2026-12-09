"""Recheck every published portrait against the frozen v5 inputs and Git rules."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from PIL import Image
from publication import manifest_identity, require
from snapshot import RAW, REPOSITORY

ROOT = Path(__file__).resolve().parent
LIMIT = 32 * 1024 * 1024
REF = re.compile(r'[0-9a-f]{40}')
CONFIG = re.compile(r'[0-9]{14}')


def download(url: str) -> bytes:
    for attempt in range(3):
        try:
            with urlopen(url, timeout=25) as response:
                content = response.read(LIMIT + 1)
            require(len(content) <= LIMIT, f'Oversized resource: {url}')
            return content
        except HTTPError as error:
            if attempt == 2 or error.code not in {408, 429, 500, 502, 503, 504}:
                raise
        except URLError as error:
            if attempt == 2 or not isinstance(
                error.reason, (TimeoutError, ConnectionError)
            ):
                raise
        except (TimeoutError, ConnectionError):
            if attempt == 2:
                raise
        sleep(2**attempt)
    raise AssertionError('Unreachable download retry state')


def rgba_sha256(data: bytes, label: str) -> str:
    try:
        with Image.open(io.BytesIO(data)) as image:
            require(
                image.format == 'PNG' and image.width * image.height <= 16_000_000,
                f'Invalid PNG: {label}',
            )
            return hashlib.sha256(image.convert('RGBA').tobytes()).hexdigest()
    except OSError as error:
        raise ValueError(f'Invalid PNG: {label}: {error}') from error


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reviewed_rules() -> dict[int, dict]:
    rules = json.loads((ROOT / 'manifest.json').read_bytes())
    evidence = json.loads((ROOT / 'evidence.json').read_bytes())
    require(
        rules.get('format') == 'seer-portrait-calibration-patch',
        'Unexpected reviewed rule format',
    )
    rows = {row['id']: row for row in rules['corrections']}
    proofs = {row['id']: row for row in evidence['verified']}
    require(set(rows) == set(proofs), 'Rules and evidence disagree on display IDs')
    for ident, row in rows.items():
        proof = proofs[ident]
        require(
            row['replacement']['pixels_sha256']
            == proof['replacement']['pixels_sha256'],
            f'Evidence and rule disagree on replacement pixels: {ident}',
        )
        require(
            row['apply_if']['official_portrait_pixels_sha256']
            == proof['original']['pixels_sha256'],
            f'Evidence and rule disagree on official pixels: {ident}',
        )
    return rows


def check_aliases(rows: list[dict], aliases: dict[int, int]) -> None:
    for row in rows:
        ident = row['id']
        require(
            ident in aliases and aliases[ident] == row['official_model']['id'],
            f'Official model mapping changed or missing: {ident}',
        )


def check_baseline(database: Path, manifest: Path, config_commit: str) -> None:
    require(
        REF.fullmatch(config_commit) is not None,
        'Missing frozen config source revision',
    )
    identity = manifest_identity(manifest)
    entries = identity['entries']
    require(
        CONFIG.fullmatch(identity['config']) is not None,
        'Invalid snapshot config version',
    )
    rules = reviewed_rules()
    require(
        set(map(int, entries)) == set(rules),
        'Published snapshot does not cover exactly the reviewed display IDs',
    )
    for key, entry in entries.items():
        ident = int(key)
        rule = rules[ident]
        require(entry['rule'] == rule['replacement']['type'], f'Rule mismatch: {ident}')
        require(
            entry['pixels_sha256'] == rule['replacement']['pixels_sha256'],
            f'Replacement pixels drifted from the reviewed rule: {ident}',
        )
        source_id = rule['replacement'].get('source_id')
        donor = entry.get('donor')
        if source_id is not None:
            require(
                type(donor) is dict and donor.get('id') == source_id,
                f'Donor identity drifted from the reviewed rule: {ident}',
            )
        else:
            require(
                type(donor) is dict and donor.get('id') == 70,
                f'Legacy shared-model donor drifted from the reviewed rule: {ident}',
            )
    with sqlite3.connect(f'{database.resolve().as_uri()}?mode=ro', uri=True) as conn:
        metadata = dict(conn.execute('SELECT key, value FROM seerapi_metadata'))
        rows = dict(
            conn.execute(
                'SELECT asset_key, source FROM render_asset_manifest '
                "WHERE asset_kind = 'pet_body' AND available = 1"
            )
        )
        embedded = {
            int(display): (sha, pixels)
            for display, sha, pixels in conn.execute(
                'SELECT display_id, replacement_sha256, replacement_pixels_sha256 '
                'FROM pet_portrait_correction'
            )
        }
    require(
        metadata.get('portrait_asset_revision') == identity['revision']
        and metadata.get('portrait_asset_manifest_sha256') == identity['sha256'],
        'Database does not embed the published snapshot identity',
    )
    require(
        metadata.get('config_package_version') == identity['config'],
        'Snapshot config does not match the database',
    )
    require(
        embedded
        == {
            int(key): (entry['sha256'], entry['pixels_sha256'])
            for key, entry in entries.items()
        },
        'Database correction rows differ from the manifest',
    )
    for key, entry in entries.items():
        source = rows.get(key)
        if source is not None:
            require(
                source
                == f'{REPOSITORY}@{identity["revision"]}:{entry["path"]}#blob:{entry["blob_sha1"]}',
                f'Render asset row does not point at the snapshot: {key}',
            )
    raw_config = (
        'https://raw.githubusercontent.com/Murmansk-Seer/config-sources/'
        f'{config_commit}/unity'
    )
    version = download(f'{raw_config}/.version').decode('ascii').strip()
    require(
        version == identity['config'], 'Config snapshot does not match the v5 database'
    )
    for key, entry in entries.items():
        ident = int(key)
        rule = rules[ident]
        original = download(
            RAW.format(
                repository=REPOSITORY, ref=identity['base_revision'], path=entry['path']
            )
        )
        require(
            rgba_sha256(original, f'{ident}@base')
            == rule['apply_if']['official_portrait_pixels_sha256'],
            f'Official portrait pixels changed; re-audit {ident} before republishing',
        )
        corrected = download(
            RAW.format(
                repository=REPOSITORY, ref=identity['revision'], path=entry['path']
            )
        )
        require(
            sha256(corrected) == entry['sha256'],
            f'Published portrait bytes differ from the manifest: {ident}',
        )
        require(
            rgba_sha256(corrected, f'{ident}@snapshot') == entry['pixels_sha256'],
            f'Published portrait pixels differ from the manifest: {ident}',
        )
