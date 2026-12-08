"""Combine verified release display IDs and official Unity package manifests."""

from collections.abc import Callable
import json
from pathlib import Path
import re
import sqlite3
import sys

from original_catalog import Asset, OriginalCatalog
from verify_mapping_publication import verify

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from config_package_sources import parse_package_manifest

BODY = re.compile(r'Assets/Art/Ui/assets/pet/body/([1-9][0-9]{0,9})\.png')


def build_catalog(
    database: Path,
    publication: Path,
    default_manifest: bytes,
    model_manifest: bytes,
    model_aliases: dict[int, int],
    read_bundle: Callable[[str], bytes],
) -> OriginalCatalog:
    verify(database, publication)
    with sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True) as db:
        known = {
            ident
            for (ident,) in db.execute(
                'SELECT resource_id FROM pet UNION SELECT resource_id FROM pet_skin'
            )
            if 0 < ident < 10**10
        }
    document = json.loads((publication / 'portrait-mappings.json').read_bytes())
    models = parse_package_manifest(model_manifest, include_dependencies=True)
    wanted: dict[int, tuple[str, ...]] = {}
    for row in document['rows']:
        ident = row['display_id']
        model = row['official_model']
        # An alias is mandatory for a display ID using a different model.
        if model_aliases.get(ident, ident) != model['id']:
            continue
        indices = models.asset_dependencies.get(model['asset'], ())
        hashes = tuple(models.bundles[index].file_hash for index in indices)
        if len(hashes) == len(model['hashes']) and set(hashes) == set(model['hashes']):
            wanted[ident] = tuple(model['hashes'])
    default = parse_package_manifest(default_manifest, include_dependencies=True)
    assets = {
        ident: Asset(key, bundle.file_hash, wanted.get(ident, ()))
        for key, bundle in default.assets.items()
        if (match := BODY.fullmatch(key)) is not None and (ident := int(match[1])) > 0
    }
    return OriginalCatalog(
        frozenset(
            known | assets.keys() | {row['display_id'] for row in document['rows']}
        ),
        assets,
        read_bundle,
    )
