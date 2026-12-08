"""WSGI entry point for the verified portrait Release."""

import json
import logging
import os
from pathlib import Path

from mapping_registry import hex_digest
from portrait_live import LivePortraitApplication
from verify_mapping_publication import verify

LOG = logging.getLogger(__name__)


def load_application(publication: Path) -> LivePortraitApplication:
    """Reject staged inputs before the server starts accepting requests."""
    index = json.loads((publication / 'portrait-mapping-index.json').read_bytes())
    digest = hex_digest(index['publication']['database_sha256'], 64).encode('ascii')
    marker = publication / 'seerapi-data-verified.sha256'
    if marker.stat().st_size > 256 or marker.read_bytes().split() != [
        digest,
        b'seerapi-data.sqlite',
    ]:
        raise ValueError(
            'The portrait publication differs from the verified Release marker'
        )
    verify(publication / 'seerapi-data.sqlite', publication)
    return LivePortraitApplication(
        publication,
        lambda ident, reason: LOG.warning(
            'Portrait review display_id=%d reason=%s', ident, reason
        ),
    )


def from_environment() -> LivePortraitApplication:
    return load_application(
        Path(os.environ['SEER_PORTRAIT_PUBLICATION']).resolve(strict=True)
    )
