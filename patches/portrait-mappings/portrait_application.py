"""Build the HTTP application from one verified publication and official catalogs."""

import argparse
import json
import logging
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener
from wsgiref.simple_server import WSGIRequestHandler, make_server

from mapping_registry import hex_digest
from portrait_catalog import build_catalog
from portrait_wsgi import create_application
from raw_sources import build_resolver
from unity_portrait_source import MAX_BUNDLE_BYTES

OFFICIAL_BUNDLES = 'https://newseer.61.com/Assets/StandaloneWindows64/DefaultPackage/'
MAX_H5_BYTES = 32 * 1024 * 1024
LOG = logging.getLogger(__name__)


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


class PreviewRequestHandler(WSGIRequestHandler):
    def get_environ(self):
        environ = super().get_environ()
        environ['RAW_URI'] = self.path
        return environ


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Preview the verified portrait service locally'
    )
    parser.add_argument('publication', type=Path)
    parser.add_argument('default_manifest', type=Path)
    parser.add_argument('model_manifest', type=Path)
    parser.add_argument('model_aliases', type=Path)
    parser.add_argument('--port', type=int, default=8080)
    args = parser.parse_args()
    aliases = json.loads(args.model_aliases.read_bytes())
    if not isinstance(aliases, dict) or any(
        not key.isascii()
        or not key.isdecimal()
        or type(value) is not int
        or not 0 < int(key) < 10**10
        or not 0 < value < 10**10
        for key, value in aliases.items()
    ):
        parser.error('Invalid display-to-model aliases')
    logging.basicConfig(level=logging.INFO)
    app = create_portrait_application(
        args.publication,
        args.default_manifest.read_bytes(),
        args.model_manifest.read_bytes(),
        {int(key): value for key, value in aliases.items()},
        lambda ident, reason: LOG.warning(
            'Portrait review display_id=%d reason=%s', ident, reason
        ),
    )
    with make_server(
        '127.0.0.1', args.port, app, handler_class=PreviewRequestHandler
    ) as server:
        LOG.info(
            'Portrait preview listening at http://127.0.0.1:%d', server.server_port
        )
        server.serve_forever()


if __name__ == '__main__':
    main()
