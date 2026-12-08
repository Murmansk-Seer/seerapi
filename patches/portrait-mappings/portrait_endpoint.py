"""Host-independent candidate; all asset discovery is supplied by trusted adapters."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import re
from typing import Protocol

from PIL import Image


class Absent(Exception):
    """The authoritative catalog confirms this display ID does not exist."""


class Unavailable(Exception):
    """Catalog or known original source unavailable / existence undetermined."""


@dataclass(frozen=True)
class Original:
    png: bytes
    portrait_bundle_hash: str
    model_bundle_hashes: tuple[str, ...]
    placement_matches: bool = True


@dataclass(frozen=True)
class Rule:
    # The donor key is a trusted registry key, never a request-provided URL.
    donor_key: str
    original_pixels: str
    original_bundle: str
    model_hashes: tuple[str, ...]
    donor_pixels: str
    donor_bytes: str


class Loader(Protocol):
    def original(self, display_id: int) -> Original: ...
    def donor_original(self, key: str) -> bytes: ...


@dataclass(frozen=True)
class Response:
    status: int
    headers: Mapping[str, str]
    body: bytes


def fingerprints(data: bytes) -> tuple[str, str]:
    # Matches seerapi/patches/portrait-corrections/build.py: RGBA raw bytes.
    with Image.open(BytesIO(data)) as image:
        if image.format != 'PNG':
            raise ValueError('not PNG')
        pixels = sha256(image.convert('RGBA').tobytes()).hexdigest()
    return sha256(data).hexdigest(), pixels


def response(status: int, body: bytes = b'', state: str | None = None) -> Response:
    headers = {'Cache-Control': 'no-store'}
    if state:
        headers['X-Seer-Portrait-Status'] = state
        headers['Content-Type'] = 'image/png'
    return Response(status, headers, body)


class Resolver:
    def __init__(
        self,
        loader: Loader,
        rules: Mapping[int, Rule],
        review: Callable[[int, str], None],
    ):
        self.loader, self.rules, self.review = loader, dict(rules), review

    def flag(self, ident: int, reason: str) -> None:
        # Telemetry is advisory; it must not alter the response.
        try:
            self.review(ident, reason)
        except Exception:
            pass

    def resolve(self, ident: int) -> Response:
        try:
            origin = self.loader.original(ident)
        except Absent:
            return response(404)
        except Exception:
            return response(503)
        try:
            _, pixels = fingerprints(origin.png)
        except Exception:
            self.flag(ident, 'invalid-original')
            return response(503)
        rule = self.rules.get(ident)
        if rule is None:
            return response(200, origin.png, 'original')
        if not origin.placement_matches:
            self.flag(ident, 'placement-evidence-mismatch')
            return response(200, origin.png, 'uncorrected')
        if pixels == rule.donor_pixels:
            # A correct official portrait still needs the current model evidence.
            if origin.model_bundle_hashes == rule.model_hashes:
                return response(200, origin.png, 'official-correct')
            self.flag(ident, 'model-mismatch')
            return response(200, origin.png, 'uncorrected')
        if (
            pixels != rule.original_pixels
            or origin.portrait_bundle_hash != rule.original_bundle
            or origin.model_bundle_hashes != rule.model_hashes
        ):
            self.flag(ident, 'origin-evidence-mismatch')
            return response(200, origin.png, 'uncorrected')
        try:
            donor = self.loader.donor_original(rule.donor_key)
            donor_bytes, donor_pixels = fingerprints(donor)
        except Exception:
            self.flag(ident, 'donor-unavailable')
            return response(200, origin.png, 'uncorrected')
        if (donor_bytes, donor_pixels) != (rule.donor_bytes, rule.donor_pixels):
            self.flag(ident, 'donor-evidence-mismatch')
            return response(200, origin.png, 'uncorrected')
        return response(200, donor, 'corrected')


def handle(method: str, path: str, query: str, resolver: Resolver) -> Response:
    """Adapter boundary. The host must pass the raw request path and query."""
    if method != 'GET':
        return response(405)
    # Reject all query parameters, encoded paths, aliases and noncanonical IDs.
    match = re.fullmatch(r'/v1/portraits/([1-9][0-9]{0,9})\.png', path)
    if not match or query:
        return response(400)
    return resolver.resolve(int(match.group(1)))
