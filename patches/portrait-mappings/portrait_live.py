"""Refresh the official portrait inputs together before serving a generation."""

from collections.abc import Callable
from hashlib import md5
import logging
from pathlib import Path
import re
import sys
from threading import Lock
from time import monotonic, time_ns

from mapping_registry import hex_digest
from portrait_application import create_portrait_application, read_official
from unity_portrait_source import MAX_BUNDLE_BYTES

from solaris.parse.parsers.monsters import MonstersParser

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from build_http import extract_text_assets
from config_package_sources import parse_package_manifest

LOG = logging.getLogger(__name__)
OFFICIAL = 'https://newseer.61.com/Assets/StandaloneWindows64/'
PACKAGES = ('DefaultPackage', 'PetAnimPackage', 'ConfigPackage')
MANIFEST_LIMIT = 32 * 1024 * 1024


class LivePortraitApplication:
    """Serve only a fully refreshed generation after the refresh deadline."""

    def __init__(
        self,
        publication: Path,
        review: Callable[[int, str], None],
        *,
        refresh_seconds: int = 300,
        download: Callable[[str, int], bytes] = read_official,
    ):
        if refresh_seconds < 1:
            raise ValueError('Refresh interval must be positive')
        self.publication = publication
        self.review = review
        self.refresh_seconds = refresh_seconds
        self.download = download
        self.lock = Lock()
        self.deadline = 0.0
        self.versions: tuple[str, ...] = ()
        self.application = None
        self.available = False

    def refresh(self) -> None:
        with self.lock:
            if monotonic() < self.deadline:
                return
            try:
                versions = tuple(
                    self.download(
                        f'{OFFICIAL}{name}/PackageManifest_{name}.version?t={time_ns()}',
                        128,
                    )
                    .decode('ascii')
                    .strip()
                    for name in PACKAGES
                )
                if not all(re.fullmatch(r'[0-9]{14}', version) for version in versions):
                    raise ValueError('Invalid official portrait package version')
                if versions != self.versions:
                    self.application = self.build(versions)
                    self.versions = versions
                self.available = self.application is not None
                self.deadline = monotonic() + self.refresh_seconds
            except Exception:
                LOG.exception('Official portrait inputs could not be refreshed')
                self.available = False
                self.deadline = monotonic() + min(15, self.refresh_seconds)

    def build(self, versions: tuple[str, ...]):
        default, model, config = (
            self.download(
                f'{OFFICIAL}{name}/PackageManifest_{name}_{version}.bytes',
                MANIFEST_LIMIT,
            )
            for name, version in zip(PACKAGES, versions)
        )
        manifest = parse_package_manifest(config)
        bundles = {
            bundle
            for path, bundle in manifest.assets.items()
            if path.rsplit('/', 1)[-1].lower() == 'monsters.bytes'
        }
        if len(bundles) != 1:
            raise ValueError('Ambiguous official monsters asset bundle')
        bundle = bundles.pop()
        digest = hex_digest(bundle.file_hash, 32)
        raw = self.download(f'{OFFICIAL}ConfigPackage/{digest}', MAX_BUNDLE_BYTES)
        if (
            len(raw) != bundle.file_size
            or md5(raw, usedforsecurity=False).hexdigest() != digest
        ):
            raise ValueError('Official monsters bundle failed integrity verification')
        monsters = MonstersParser().parse(
            extract_text_assets(raw, {'monsters.bytes'})['monsters.bytes']
        )
        aliases = {
            row['id']: row.get('real_id') or row['id']
            for row in monsters['monsters']['monster']
        }
        return create_portrait_application(
            self.publication, default, model, aliases, self.review
        )

    def __call__(self, environ, start_response):
        self.refresh()
        application = self.application
        if not self.available or application is None:
            start_response(
                '503 Service Unavailable',
                [('Cache-Control', 'no-store'), ('Content-Length', '0')],
            )
            return [b'']
        return application(environ, start_response)
