"""Build the HTTP application from one verified publication and official catalogs."""

import json
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener

from mapping_registry import hex_digest
from portrait_catalog import build_catalog
from portrait_wsgi import create_application
from raw_sources import build_resolver
from unity_portrait_source import MAX_BUNDLE_BYTES

OFFICIAL_BUNDLES = 'https://newseer.61.com/Assets/StandaloneWindows64/DefaultPackage/'
MAX_H5_BYTES = 32 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_official(url: str, maximum: int) -> bytes:
    with build_opener(NoRedirect()).open(url, timeout=12) as stream:
        result = stream.read(maximum + 1)
    if not 0 < len(result) <= maximum:
        raise ValueError('Invalid official resource size')
    return result


def read_unity_bundle(bundle_hash: str) -> bytes:
    return read_official(
        OFFICIAL_BUNDLES + hex_digest(bundle_hash, 32), MAX_BUNDLE_BYTES
    )


def create_portrait_application(
    publication: Path,
    default_manifest: bytes,
    model_manifest: bytes,
    model_aliases: dict[int, int],
    review,
    *,
    read_bundle=read_unity_bundle,
    read_h5=None,
):
    """Build an isolated generation before the host accepts requests."""
    original = build_catalog(
        publication / 'seerapi-data.sqlite',
        publication,
        default_manifest,
        model_manifest,
        model_aliases,
        read_bundle,
    )
    index = json.loads((publication / 'portrait-mapping-index.json').read_bytes())
    mapping = (publication / 'portrait-mappings.json').read_bytes()
    resolver = build_resolver(
        mapping,
        index['mapping']['sha256'],
        original,
        read_bundle,
        read_h5 or (lambda url: read_official(url, MAX_H5_BYTES)),
        review,
    )
    return create_application(resolver)
