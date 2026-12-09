"""Select raw original portraits from a validated official asset catalog."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from mapping_registry import hex_digest
from portrait_endpoint import Absent, Original, Unavailable
from unity_portrait_source import decode_original_texture


@dataclass(frozen=True)
class Asset:
    key: str
    bundle_hash: str
    model_hashes: tuple[str, ...]
    placement_matches: bool = True


class OriginalCatalog:
    def __init__(
        self,
        known_display_ids: frozenset[int],
        assets: Mapping[int, Asset],
        read_bundle: Callable[[str], bytes],
    ):
        self.known = known_display_ids
        self.assets = dict(assets)
        self.read_bundle = read_bundle
        if not self.assets.keys() <= self.known:
            raise ValueError('Portrait assets outside the display catalog')
        for ident, asset in self.assets.items():
            if asset.key != f'Assets/Art/Ui/assets/pet/body/{ident}.png':
                raise ValueError('Portrait asset key does not match its display ID')
            hex_digest(asset.bundle_hash, 32)
            for fingerprint in asset.model_hashes:
                hex_digest(fingerprint, 32)

    def __call__(self, display_id: int) -> Original:
        if display_id not in self.known:
            raise Absent(display_id)
        if (asset := self.assets.get(display_id)) is None:
            raise Unavailable(display_id)
        return Original(
            decode_original_texture(
                self.read_bundle(asset.bundle_hash), asset.bundle_hash, asset.key
            ),
            asset.bundle_hash,
            asset.model_hashes,
            asset.placement_matches,
        )
