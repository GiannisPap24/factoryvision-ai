"""The import exercise accepts only exact local fixtures, never proposal input."""

from io import BytesIO
from zipfile import ZipFile

import pytest

from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_import as bulk
from factoryvision.inference import uploads


def test_example_files_match_the_rehearsal_and_keep_all_views_together():
    files = bulk.example(bulk.FIRST) + bulk.example(bulk.SECOND)
    with ZipFile(BytesIO(bulk.example_zip())) as archive:
        assert len(archive.namelist()) == 12
        assert tuple(archive.read(name) for name in archive.namelist()) == files
        assert all(
            name.startswith("FV-") and name.endswith((".png", ".jpg")) and "/" not in name
            for name in archive.namelist()
        )
    assert len(set(files)) == 12
    first = bulk.import_session(files[:6])
    assert len(first) == 6 and len({r.sample.parent for r in first}) == 4
    assert {r.sample.source for r in first} == {101, 102}
    assert [r.sample.view for r in first[:2]] == [1, 2]
    all_rows = bulk.import_session(files[6:], first)
    assert len(first) == 6 and len(all_rows) == 12
    assert all_rows == bulk.import_session(files)
    assert bulk.import_session(files[::-1]) == all_rows[::-1]
    assert [r.sample.code for r in all_rows] == [f"FV-{i:02d}" for i in range(1, 13)]
    assert len({r.sample.parent for r in all_rows}) == 8
    for entry in all_rows:
        assert (entry.width, entry.height) == (320, 192)
        assert not hasattr(entry, "image") and not hasattr(entry, "split")
        assert entry.pixels not in repr(entry)


def test_failed_batch_never_changes_previous_or_exposes_bad_payloads(monkeypatch):
    prior = bulk.import_session(bulk.example(bulk.SECOND))
    files = bulk.example(bulk.MIXED)
    assert files[1] != files[2]
    seen = []
    decode = uploads.decode_upload

    def track(data):
        seen.append(data)
        return decode(data)

    monkeypatch.setattr(uploads, "decode_upload", track)
    result = bulk.preview(files, prior)
    assert not result.ready
    assert [r.reason for r in result.rows] == [
        bulk.READY,
        bulk.DUPLICATE,
        bulk.DUPLICATE,
        bulk.INVALID,
        bulk.UNKNOWN,
        bulk.SIZE,
    ]
    assert files[4] not in seen and b"" not in seen
    assert result.rows[1].entry.pixels == result.rows[2].entry.pixels
    with pytest.raises(ds.Rejected, match="No rows"):
        bulk.import_session(files, prior)
    assert prior == bulk.import_session(bulk.example(bulk.SECOND))
    assert len(bulk.import_session(files[:2], prior)) == 8


def test_conflicts_with_previous_survive_reencoding_and_block_valid_siblings():
    first = bulk.example(bulk.FIRST)
    prior = bulk.import_session(first)
    reencoded = bulk.example(bulk.MIXED)[2]
    more = bulk.example(bulk.SECOND)
    mixed = (first[1], more[1], reencoded, more[1], more[5])
    preview = bulk.preview(mixed, prior)
    assert [r.reason for r in preview.rows] == [
        bulk.PREVIOUS,
        bulk.DUPLICATE,
        bulk.PREVIOUS,
        bulk.DUPLICATE,
        bulk.READY,
    ]
    with pytest.raises(ds.Rejected):
        bulk.import_session(mixed, prior)
    assert bulk.preview(more, prior).ready


def test_selection_and_payload_limits_before_decode(monkeypatch):
    def forbidden(*args):
        pytest.fail("Never decode an unrecognized file or an over-budget batch")

    monkeypatch.setattr(uploads, "decode_upload", forbidden)
    for payloads in ((), (b"a",) * 13, [], None):
        with pytest.raises(ds.Rejected):
            bulk.preview(payloads)
    with pytest.raises(ds.Rejected):
        bulk.example("unknown")
    with pytest.raises(ds.Rejected):
        bulk.preview((b"a",), ("untrusted",))
    with pytest.raises(ds.Rejected):
        bulk.check_budget([-1], 0)
    bulk.check_budget([uploads.MAX_BYTES] * 4, 236)
    with pytest.raises(ds.Rejected, match="240"):
        bulk.check_budget([1], 240)
    large = b"x" * uploads.MAX_BYTES
    with pytest.raises(ds.Rejected, match="32 MiB"):
        bulk.preview((large,) * 4 + (b"a",))
    files = (large + b"x", b"unapproved metadata", b"", None, bytearray(b"1"), bulk.example_zip())
    result = bulk.preview(files)
    assert [r.reason for r in result.rows] == [
        bulk.TOO_LARGE,
        bulk.UNKNOWN,
        bulk.INVALID,
        bulk.INVALID,
        bulk.INVALID,
        bulk.UNKNOWN,
    ]
    assert "unapproved metadata" not in repr(result)
    with pytest.raises(ds.Rejected):
        bulk.import_session(files)


def test_protected_and_normalized_limits_are_independent(monkeypatch):
    first = bulk.example(bulk.FIRST)
    pixels = bulk.preview(first).rows[0].entry.pixels
    monkeypatch.setattr(uploads, "protected_hashes", lambda: ({ds._digest(first[1])}, {pixels}))
    assert [r.reason for r in bulk.preview(first[:3]).rows] == [
        bulk.REJECTED,
        bulk.REJECTED,
        bulk.READY,
    ]
    buf = BytesIO()
    monkeypatch.setattr(uploads, "protected_hashes", lambda: (set(), set()))
    uploads.decode_upload(first[1]).save(buf, "PNG")
    monkeypatch.setattr(uploads, "protected_hashes", lambda: ({ds._digest(buf.getvalue())}, set()))
    assert bulk.preview((first[1],)).rows[0].reason == bulk.REJECTED
    monkeypatch.setattr(uploads, "protected_hashes", lambda: (set(), set()))
    # The first PNG was compressed more tightly than the proposal's normalization.
    monkeypatch.setattr(ds, "MAX_TOTAL", len(first[0]))
    report = bulk.preview((first[0],))
    assert report.limit == bulk.NORMALIZED and not report.ready
    with pytest.raises(ds.Rejected):
        bulk.import_session((first[0],))


def test_generated_zip_cannot_feed_the_separate_study_builder():
    from test_dataset_builder import row

    for data in (
        bulk.example(bulk.FIRST) + bulk.example(bulk.SECOND) + (bulk.example(bulk.MIXED)[2],)
    ):
        with pytest.raises(ds.Rejected, match="Generated bulk practice"):
            row(payload=data)
    # An unrelated generated test control of the same dimensions still follows the usual checks.
    control = BytesIO()
    from PIL import Image

    Image.new("RGB", (320, 192), "grey").save(control, "PNG")
    assert row(payload=control.getvalue()).record.height == 192
