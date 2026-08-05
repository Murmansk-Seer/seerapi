"""Publish per-pet reference facts from explicit client glossary links."""

from __future__ import annotations

import sqlite3


def replace_pet_special_effect_facts(
    connection: sqlite3.Connection, *, now: float
) -> tuple[int, int]:
    """Rebuild fact and provenance rows without inferring state ownership."""
    connection.executescript(
        """
        DROP TABLE IF EXISTS pet_special_effect_source;
        DROP TABLE IF EXISTS pet_special_effect;
        CREATE TABLE pet_special_effect (
            pet_id INTEGER NOT NULL,
            effect_key TEXT NOT NULL,
            glossary_id INTEGER NOT NULL,
            status_id INTEGER,
            name TEXT NOT NULL,
            description TEXT,
            sort_id INTEGER,
            updated_at REAL NOT NULL,
            PRIMARY KEY (pet_id, effect_key)
        );
        CREATE TABLE pet_special_effect_source (
            pet_id INTEGER NOT NULL,
            effect_key TEXT NOT NULL,
            source_kind TEXT NOT NULL,
            source_id INTEGER NOT NULL,
            resolution_rule TEXT NOT NULL,
            source_detail TEXT,
            updated_at REAL NOT NULL,
            PRIMARY KEY (pet_id, effect_key, source_kind, source_id)
        );
        """
    )
    rows = connection.execute(
        """
        SELECT DISTINCT link.pet_id, entry.id, entry.name, entry.desc
        FROM petglossaryentrylink AS link
        JOIN glossary_entry AS entry ON entry.id = link.glossary_entry_id
        WHERE trim(entry.name) <> ''
        ORDER BY link.pet_id, entry.id
        """
    ).fetchall()
    connection.executemany(
        """
        INSERT INTO pet_special_effect VALUES (?, ?, ?, NULL, ?, ?, ?, ?)
        """,
        [
            (pet, f'g:{term}', term, name, desc, term, now)
            for pet, term, name, desc in rows
        ],
    )
    connection.executemany(
        """
        INSERT INTO pet_special_effect_source
        VALUES (?, ?, 'pet_glossary', ?, 'direct_pet_glossary', NULL, ?)
        """,
        [(pet, f'g:{term}', term, now) for pet, term, _, _ in rows],
    )
    return len(rows), len(rows)
