"""Decode a verified original Unity portrait without applying any mapping."""

from hashlib import md5
from io import BytesIO
from typing import cast

from PIL.Image import Image
import UnityPy
from UnityPy.classes import Sprite

MAX_BUNDLE_BYTES = 48 * 1024 * 1024
MAX_PIXELS = 16_000_000


def decode_original_texture(bundle: bytes, bundle_hash: str, asset_key: str) -> bytes:
    """Use the full Sprite texture, matching the historical portrait exporter."""
    if not 0 < len(bundle) <= MAX_BUNDLE_BYTES:
        raise ValueError('Invalid Unity bundle size')
    if md5(bundle, usedforsecurity=False).hexdigest() != bundle_hash:
        raise ValueError('Unity bundle does not match its official manifest')
    original = UnityPy.load(bundle).container[asset_key.lower()].read()
    if not isinstance(original, Sprite):
        raise ValueError('Portrait asset is not a Unity Sprite')
    texture = original.m_RD.texture.read()
    if not 0 < texture.m_Width * texture.m_Height <= MAX_PIXELS:
        raise ValueError('Invalid portrait texture dimensions')
    # UnityPy adds the image property to the generated Texture2D class at runtime.
    with cast(Image, getattr(texture, 'image')) as image, BytesIO() as output:
        image.save(output, format='PNG')
        return output.getvalue()
