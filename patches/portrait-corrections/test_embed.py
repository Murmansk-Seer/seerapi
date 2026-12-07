import json
import sqlite3

from build import digest
import embed
from PIL import Image
import pytest


def test_embedded_portrait_uses_display_id_and_preserves_official_source(
    tmp_path, monkeypatch
):
    database = tmp_path / 'test.sqlite'
    with sqlite3.connect(database) as db:
        db.execute('CREATE TABLE seerapi_metadata (key TEXT PRIMARY KEY, value TEXT)')
        db.execute('CREATE TABLE pet (id INTEGER PRIMARY KEY)')
        db.execute('INSERT INTO pet VALUES (70)')
    image_path = tmp_path / 'portrait-15829.png'
    Image.new('RGBA', (1, 1), (255, 0, 0, 255)).save(image_path)
    png = image_path.read_bytes()
    row = {
        'id': 15829,
        'apply_if': {'official_portrait_pixels_sha256': 'a' * 64},
        'replacement': {
            'path': image_path.name,
            'sha256': digest(png),
            'pixels_sha256': digest(bytes((255, 0, 0, 255))),
        },
    }
    manifest = tmp_path / 'portrait-corrections-manifest.json'
    source = {
        'format': 'seer-portrait-corrections',
        'version': 1,
        'patch_version': '20261207-v1',
        'corrections': [row],
    }
    manifest.write_text(json.dumps(source), encoding='utf-8')

    def reject(*_args):
        raise ValueError('Official pixels changed')

    monkeypatch.setattr(embed, 'check_baseline', reject)
    with pytest.raises(ValueError, match='Official pixels changed'):
        embed.embed(database, manifest, 'b' * 40)
    with sqlite3.connect(database) as db:
        assert not db.execute(
            "SELECT 1 FROM sqlite_schema WHERE name = 'pet_portrait_correction'"
        ).fetchall()
    monkeypatch.setattr(embed, 'check_baseline', lambda *_args: None)
    embed.embed(database, manifest, 'b' * 40)
    with sqlite3.connect(database) as db:
        assert db.execute('SELECT id FROM pet').fetchall() == [(70,)]
        assert db.execute(
            'SELECT display_id, png FROM pet_portrait_correction'
        ).fetchall() == [(15829, png)]
    source['corrections'] = []
    manifest.write_text(json.dumps(source), encoding='utf-8')
    embed.embed(database, manifest, 'b' * 40)
    with sqlite3.connect(database) as db:
        assert (
            db.execute('SELECT display_id FROM pet_portrait_correction').fetchall()
            == []
        )
