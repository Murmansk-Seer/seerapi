"""Bind verified portrait rules to authoritative raw source adapters."""

import json
from urllib.parse import urlsplit

from mapping_registry import hex_digest, load_rules
from portrait_endpoint import Resolver
from unity_portrait_source import decode_original_texture


def build_resolver(payload, expected_sha256, original, read_bundle, read_h5, review):
    """Construct a resolver only after validating the full donor catalog."""
    rules = load_rules(payload, expected_sha256)
    donors = {}
    for row in json.loads(payload)['rows']:
        donor = row['donor']
        source = donor['source']
        ident = donor['source_id']
        if type(ident) is not int or not 0 < ident < 10**10:
            raise ValueError('Invalid donor display ID')
        if donor['type'] == 'desktop_reciprocal_swap':
            bundle = hex_digest(source['bundle_hash'], 32)
            asset = source['asset']
            if (
                source['package'] != 'DefaultPackage'
                or asset != f'Assets/Art/Ui/assets/pet/body/{ident}.png'
            ):
                raise ValueError('Invalid raw Unity donor')
            donors[str(row['display_id'])] = (bundle, asset)
        elif donor['type'] in {
            'official_legacy_own_id',
            'official_legacy_shared_model',
        }:
            url = source['url']
            parsed = urlsplit(url)
            if (
                parsed.scheme != 'https'
                or parsed.netloc != 'seerh5.61.com'
                or parsed.path != f'/resource/assets/fightResource/pet/{ident}.png'
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError('Invalid raw H5 donor')
            donors[str(row['display_id'])] = (url, None)
        else:
            raise ValueError('Unknown raw donor type')

    class Sources:
        def original(self, display_id):
            return original(display_id)

        def donor_original(self, key):
            locator, asset = donors[key]
            if asset is None:
                return read_h5(locator)
            return decode_original_texture(read_bundle(locator), locator, asset)

    return Resolver(Sources(), rules, review)
