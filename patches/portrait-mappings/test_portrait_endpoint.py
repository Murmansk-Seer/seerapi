from io import BytesIO
import unittest

from PIL import Image, PngImagePlugin
from portrait_endpoint import Absent, Original, Resolver, Rule, fingerprints, handle


def png(color, metadata=False):
    out = BytesIO()
    info = PngImagePlugin.PngInfo()
    if metadata:
        info.add_text('note', 'different encoding')
    Image.new('RGBA', (2, 2), color).save(out, format='PNG', pnginfo=info)
    return out.getvalue()


class Loader:
    def __init__(self, original: Original, donor: bytes | None):
        self.source = original
        self.donor = donor
        self.calls: list[tuple[str, int | str]] = []

    def original(self, display_id: int) -> Original:
        self.calls.append(('original', display_id))
        if display_id == 404:
            raise Absent()
        if display_id == 503:
            raise OSError()
        return self.source

    def donor_original(self, key: str) -> bytes:
        self.calls.append(('donor_original', key))
        if self.donor is None:
            raise OSError()
        return self.donor


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.raw = png('red')
        self.donor = png('blue')
        self.loader = Loader(Original(self.raw, 'bundle', ('model',)), self.donor)
        self.rule = Rule(
            'source:2',
            fingerprints(self.raw)[1],
            'bundle',
            ('model',),
            fingerprints(self.donor)[1],
            fingerprints(self.donor)[0],
        )
        self.events = []
        self.resolver = Resolver(
            self.loader, {1: self.rule}, lambda *x: self.events.append(x)
        )

    def get(self, path='/v1/portraits/1.png', query=''):
        return handle('GET', path, query, self.resolver)

    def test_corrected_reads_raw_donor_once(self):
        result = self.get()
        assert (result.status, result.body) == (200, self.donor)
        assert result.headers['X-Seer-Portrait-Status'] == 'corrected'
        assert self.loader.calls == [('original', 1), ('donor_original', 'source:2')]

    def test_byte_and_pixels_are_distinct_gates(self):
        other = png('blue', True)
        assert fingerprints(other)[1] == fingerprints(self.donor)[1]
        assert fingerprints(other)[0] != fingerprints(self.donor)[0]
        self.loader.donor = other
        result = self.get()
        assert (result.body, result.headers['X-Seer-Portrait-Status']) == (
            self.raw,
            'uncorrected',
        )
        assert self.events[-1][1] == 'donor-evidence-mismatch'

    def test_source_pixel_equivalence_and_evidence_gates(self):
        self.loader.source = Original(png('red', True), 'bundle', ('model',))
        assert self.get().headers['X-Seer-Portrait-Status'] == 'corrected'
        for source in (
            Original(self.raw, 'changed', ('model',)),
            Original(self.raw, 'bundle', ('changed',)),
            Original(png('green'), 'bundle', ('model',)),
        ):
            self.loader.source = source
            assert self.get().headers['X-Seer-Portrait-Status'] == 'uncorrected'

    def test_official_correct_requires_model_evidence(self):
        self.loader.source = Original(self.donor, 'new-bundle', ('model',))
        assert self.get().headers['X-Seer-Portrait-Status'] == 'official-correct'
        self.loader.source = Original(self.donor, 'new-bundle', ('new-model',))
        assert self.get().headers['X-Seer-Portrait-Status'] == 'uncorrected'

    def test_changed_placement_falls_back_without_reading_donor(self):
        for png_bytes in (self.raw, self.donor):
            self.loader.calls.clear()
            self.loader.source = Original(png_bytes, 'bundle', ('model',), False)
            result = self.get()
            assert result.body == png_bytes
            assert result.headers['X-Seer-Portrait-Status'] == 'uncorrected'
            assert result.headers['Cache-Control'] == 'no-store'
            assert self.events[-1][1] == 'placement-evidence-mismatch'
            assert self.loader.calls == [('original', 1)]

    def test_failure_and_absence_are_no_store(self):
        for path, status in [
            ('/v1/portraits/404.png', 404),
            ('/v1/portraits/503.png', 503),
        ]:
            result = self.get(path)
            assert result.status == status
            assert result.headers['Cache-Control'] == 'no-store'
        self.loader.donor = None
        result = self.get()
        assert result.headers['X-Seer-Portrait-Status'] == 'uncorrected'
        assert result.headers['Cache-Control'] == 'no-store'

    def test_unmapped_and_invalid_requests(self):
        assert (
            self.get('/v1/portraits/2.png').headers['X-Seer-Portrait-Status']
            == 'original'
        )
        for path, query in [
            ('/v1/portraits/01.png', ''),
            ('/v1/portraits/1.png', 'url=https://x'),
            ('/v1/portraits/%31.png', ''),
            ('/v1/portraits/../1.png', ''),
        ]:
            assert self.get(path, query).status == 400
        assert handle('POST', '/v1/portraits/1.png', '', self.resolver).status == 405

    def test_invalid_original_is_503(self):
        self.loader.source = Original(b'not png', 'bundle', ('model',))
        assert self.get().status == 503


if __name__ == '__main__':
    unittest.main()
