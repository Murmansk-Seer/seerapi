"""Guard the current Release repair against partial index publication."""

from pathlib import Path


def test_repair_regenerates_and_compares_both_indexes_before_upload():
    workflow = (
        Path(__file__).resolve().parents[1]
        / '.github/workflows/sync-portrait-index.yml'
    ).read_text(encoding='utf-8')
    assert 'RELEASE: seerapi-data-latest' in workflow
    assert 'patches/portrait-corrections/publication.py' in workflow
    assert 'patches/portrait-corrections/supplement_index.py' in workflow
    assert (
        'cmp -s "$work/$INDEX" "$work/next/$INDEX" && cmp -s "$work/$SHARED" "$work/next/$SHARED"'
        in workflow
    )
    assert (
        workflow.index('supplement_index.py')
        < workflow.index('exit 0')
        < workflow.index('gh release upload')
    )
    assert 'original_snapshot' in workflow
    assert 'current_snapshot' in workflow
    assert 'cmp "$work/next/$SHARED" "$work/readback/$SHARED"' in workflow
