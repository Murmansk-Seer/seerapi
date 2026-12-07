"""Materialize the verified effective portraits in the default v5 database."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3

from build import verified_png
from publication import manifest_identity, require
from refresh import check_baseline


def embed(database: Path, manifest: Path, config_commit: str) -> None:
    manifest = manifest.resolve()
    revision, manifest_sha256 = manifest_identity(manifest)
    check_baseline(database, manifest, config_commit)
    rows = json.loads(manifest.read_bytes())['corrections']
    records = [
        (
            row['id'],
            row['apply_if']['official_portrait_pixels_sha256'],
            row['replacement']['sha256'],
            row['replacement']['pixels_sha256'],
            verified_png(manifest.parent, row['replacement']),
        )
        for row in rows
    ]
    with sqlite3.connect(database.resolve().as_uri() + '?mode=rw', uri=True) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute(
            """CREATE TABLE IF NOT EXISTS pet_portrait_correction (
                display_id INTEGER PRIMARY KEY,
                original_pixels_sha256 TEXT NOT NULL,
                replacement_sha256 TEXT NOT NULL,
                replacement_pixels_sha256 TEXT NOT NULL,
                png BLOB NOT NULL
            )"""
        )
        db.execute('DELETE FROM pet_portrait_correction')
        db.executemany(
            'INSERT INTO pet_portrait_correction VALUES (?, ?, ?, ?, ?)', records
        )
        db.executemany(
            """INSERT INTO seerapi_metadata (key, value) VALUES (?, ?)
               ON CONFLICT (key) DO UPDATE SET value = excluded.value""",
            (
                ('portrait_correction_revision', revision),
                ('portrait_correction_manifest_sha256', manifest_sha256),
            ),
        )
        require(
            db.execute('PRAGMA quick_check').fetchall() == [('ok',)],
            'Database failed integrity check after embedding corrections',
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('config_commit')
    args = parser.parse_args()
    embed(args.database, args.manifest, args.config_commit)


if __name__ == '__main__':
    main()
