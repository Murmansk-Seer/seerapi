import sqlite3

from seerapi_models import PetSpecialEffectORM, PetSpecialEffectSourceORM
from solaris.analyze.output.pet_special_effect_facts import (
    replace_pet_special_effect_facts,
)


def test_explicit_reference_does_not_merge_identically_named_terms():
    with sqlite3.connect(':memory:') as connection:
        connection.executescript(
            """
            CREATE TABLE glossary_entry (id INTEGER PRIMARY KEY, name TEXT NOT NULL, desc TEXT);
            CREATE TABLE petglossaryentrylink (pet_id INTEGER NOT NULL, glossary_entry_id INTEGER NOT NULL);
            INSERT INTO glossary_entry VALUES (4, 'A', 'Same'), (5, 'A', 'Same'), (6, 'A', 'Same');
            INSERT INTO petglossaryentrylink VALUES (51, 4), (51, 5), (51, 4);
            """
        )
        assert replace_pet_special_effect_facts(connection, now=10) == (2, 2)
        assert replace_pet_special_effect_facts(connection, now=20) == (2, 2)
        for model in (PetSpecialEffectORM, PetSpecialEffectSourceORM):
            columns = connection.execute(
                f'PRAGMA table_info({model.__tablename__})'
            ).fetchall()
            assert {row[1] for row in columns} == set(model.model_fields)
            assert {row[1] for row in columns if row[5]} == {
                column.name for column in model.__table__.primary_key
            }
        assert connection.execute(
            'SELECT effect_key, status_id FROM pet_special_effect ORDER BY effect_key'
        ).fetchall() == [('g:4', None), ('g:5', None)]
        assert connection.execute(
            'SELECT source_id, resolution_rule FROM pet_special_effect_source ORDER BY source_id'
        ).fetchall() == [(4, 'direct_pet_glossary'), (5, 'direct_pet_glossary')]
