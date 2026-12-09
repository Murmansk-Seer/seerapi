"""Build a shared, version-bound calculator index from verified v5 assets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3

from publication import database_version, digest, manifest_identity, require
from snapshot import RAW, REPOSITORY

INDEX_NAME = 'seer-supplement-index.json'
LIMIT = 32 * 1024 * 1024


def build_index(
    database: Path, sha256: str, manifest: Path, supplement: Path, base_url: str
) -> bytes:
    version = database_version(database, sha256)
    identity = manifest_identity(manifest)
    require(
        identity['config'] == version,
        'Snapshot config and database config differ',
    )
    require(supplement.stat().st_size <= LIMIT, 'Oversized pet supplement')
    raw = supplement.read_bytes()
    data = json.loads(raw)
    require(
        data['format'] == 'seer-calculator-supplement' and data['version'] == 1,
        'Expected a version 1 pet supplement',
    )
    pet = data['pet']
    pet_id = pet['id']
    entries = identity['entries']
    expected = {
        int(key): (entry['sha256'], entry['pixels_sha256'])
        for key, entry in entries.items()
    }
    with sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True) as db:
        require(
            db.execute(
                'SELECT name, type_id FROM pet WHERE id = ?', (pet_id,)
            ).fetchone()
            == (pet['name'], pet['type_id']),
            'Supplement pet does not match the v5 catalog',
        )
        stats = pet['base_stats']
        require(
            db.execute(
                'SELECT hp, atk, def, sp_atk, sp_def, spd FROM pet_base_stats WHERE id = ?',
                (pet_id,),
            ).fetchone()
            == tuple(
                stats[key]
                for key in (
                    'hp',
                    'attack',
                    'defense',
                    'special_attack',
                    'special_defense',
                    'speed',
                )
            ),
            'Supplement base stats do not match the v5 catalog',
        )
        require(
            sorted(
                row[0]
                for row in db.execute(
                    'SELECT soulmark_id FROM petsoulmarklink WHERE pet_id = ?',
                    (pet_id,),
                )
            )
            == sorted(mark['id'] for mark in data['soulmarks']),
            'Supplement soulmark links do not match the v5 catalog',
        )
        skills = db.execute(
            'SELECT skill_id, learning_level, is_fifth FROM skillinpetorm '
            'WHERE pet_id = ?',
            (pet_id,),
        ).fetchall()
        require(
            sorted(skills)
            == sorted(
                (skill['id'], skill['learning_level'], int(skill['is_fifth']))
                for skill in data['skills']
            ),
            'Supplement skill links do not match the v5 catalog',
        )
        portraits = {
            int(display): (replacement, pixels)
            for display, replacement, pixels in db.execute(
                'SELECT display_id, replacement_sha256, replacement_pixels_sha256 '
                'FROM pet_portrait_correction'
            )
        }
    require(
        portraits == expected,
        'Published portrait manifest does not match the embedded v5 portraits',
    )
    base_url = base_url.rstrip('/')
    revision = identity['revision']
    items = [
        {
            'pet_id': pet_id,
            'kind': 'pet_data',
            'revision': 'v1',
            'url': f'{base_url}/{supplement.name}',
            'sha256': digest(raw),
        },
        *(
            {
                'pet_id': int(key),
                'kind': 'portrait',
                'display_id': int(key),
                'revision': revision,
                'url': RAW.format(
                    repository=REPOSITORY, ref=revision, path=entries[key]['path']
                ),
                'sha256': entries[key]['sha256'],
            }
            for key in sorted(entries, key=int)
        ),
    ]
    return (
        json.dumps(
            {
                'format': 'seer-supplement-index',
                'version': 1,
                'publication': {
                    'database_sha256': sha256,
                    'config_package_version': version,
                },
                'items': items,
            },
            indent=2,
        )
        + '\n'
    ).encode('ascii')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('manifest', type=Path)
    parser.add_argument('supplement', type=Path)
    parser.add_argument('base_url')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_bytes(
        build_index(
            args.database, args.sha256, args.manifest, args.supplement, args.base_url
        )
    )


if __name__ == '__main__':
    main()
