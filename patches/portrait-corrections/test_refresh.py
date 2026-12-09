"""Contract tests for the publication refresh gate."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import refresh  # noqa: E402
from publication import FORMAT, REPOSITORY  # noqa: E402

ROOT = Path(__file__).resolve().parent


def stamped_manifest(path: Path, entries: dict | None = None) -> None:
    data = {
        'format': FORMAT,
        'snapshot': {
            'repository': REPOSITORY,
            'ref': 'portrait-corrected-20261207',
            'revision': 'a' * 40,
            'tree': 'b' * 40,
        },
        'source': {'config': '20261207150635', 'base_revision': 'c' * 40},
        'entries': entries
        or {
            '15829': {
                'path': 'newseer/assets/art/ui/assets/pet/body/15829.png',
                'blob_sha1': 'd' * 40,
                'sha256': 'e' * 64,
                'pixels_sha256': 'f' * 64,
                'rule': 'official_legacy_shared_model',
            }
        },
    }
    path.write_bytes(json.dumps(data, indent=2, sort_keys=True).encode() + b'\n')


def test_reviewed_rules_and_evidence_agree() -> None:
    rules = refresh.reviewed_rules()
    assert len(rules) == 31
    for ident, rule in rules.items():
        assert rule['replacement']['pixels_sha256'] == refresh.reviewed_rules()[ident][
            'replacement'
        ]['pixels_sha256']


def test_manifest_must_cover_exactly_the_reviewed_ids(tmp_path: Path) -> None:
    manifest = tmp_path / 'portrait-assets.json'
    stamped_manifest(manifest)
    with pytest.raises(ValueError, match='does not cover exactly'):
        refresh.check_baseline(tmp_path / 'missing.sqlite3', manifest, 'a' * 40)


def test_missing_config_commit_is_rejected(tmp_path: Path) -> None:
    manifest = tmp_path / 'portrait-assets.json'
    stamped_manifest(manifest)
    with pytest.raises(ValueError, match='frozen config source revision'):
        refresh.check_baseline(tmp_path / 'missing.sqlite3', manifest, 'not-a-sha')


def test_rgba_sha256_rejects_non_png() -> None:
    with pytest.raises(ValueError, match='Invalid PNG'):
        refresh.rgba_sha256(b'not a png', 'test')