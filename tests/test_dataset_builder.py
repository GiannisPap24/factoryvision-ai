"""Only generated images and disposable roles. No imports from a real collection."""

import io
import json
from dataclasses import replace
from datetime import timedelta
from zipfile import ZipFile

import pytest
from PIL import Image, PngImagePlugin
from test_inspection_access import station as station

from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as manual
from factoryvision.inference import uploads


def sample(value=70, comment="example", side=90):
    out = io.BytesIO()
    meta = PngImagePlugin.PngInfo()
    meta.add_text("Description", comment)
    Image.new("RGB", (side, 100), (value, 0, 20)).save(out, "PNG", pnginfo=meta)
    return out.getvalue()


def row(n=1, **overrides):
    options = dict(
        payload=sample(n * 70),
        source=7,
        item=n,
        capture=n,
        review=n,
        method=ds.TWO,
        split=ds.DEV,
        exposure=ds.NEW,
        observation=manual.Observation("Dent", "Major"),
        region=(1, 3, 77, 80),
    )
    return ds.candidate(**(options | overrides))


def issue(root, *items, **overrides):
    kwargs = dict(
        study=12, rights=23, days=30, prior=None, authorized=True, retain=True, approved=True
    )
    return ds.build(root, items, **(kwargs | overrides))


def test_normalized_image_and_manifest_chain(tmp_path):
    a = row()
    first = issue(tmp_path, a)
    assert first.revision == 1
    assert b"example" not in first.archive and a.record.original != a.record.png
    with ZipFile(io.BytesIO(first.archive)) as archive:
        png = f"images/{a.record.png}.png"
        assert archive.namelist() == ["manifest.json", png]
        assert archive.read("manifest.json") == first.manifest
        assert archive.read(png) == a.image
        assert not Image.open(io.BytesIO(a.image)).info
    b = row(2, split=ds.CAL)
    c = row(3, split=ds.EVAL, observation=manual.Observation(manual.CLEAR, "None"), region=None)
    other = issue(tmp_path, b, c, prior=first.manifest, days=90)
    assert other.revision == 2 and other.deadline == first.deadline
    history = json.loads(other.manifest)
    assert history[1]["parent"] == first.version and history[0]["approved_by"] is None
    assert ds.previous(other.manifest, 12) == (a.record, b.record, c.record)
    assert ds.delivery(tmp_path, other)() == other.archive
    assert ds.delivery(tmp_path, other, manifest=True)() == other.manifest
    with ZipFile(io.BytesIO(other.archive)) as archive:
        assert png not in archive.namelist()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "value",
    [
        dict(source=0),
        dict(item=True),
        dict(capture=None),
        dict(review=0),
        dict(exposure=ds.UNKNOWN),
        dict(exposure=ds.TEST),
        dict(exposure=ds.USED, split=ds.CAL),
        dict(method=ds.ONE, split=ds.EVAL),
        dict(method=""),
        dict(split=""),
        dict(region=(0, 0, 91, 100)),
        dict(region=(0, 0, 0, 1)),
        dict(region=None),
        dict(observation=manual.Observation(manual.CLEAR, "None")),
        dict(observation=manual.Observation(manual.UNCERTAIN, "Undetermined")),
        dict(observation=manual.Observation("Dent", "Undetermined")),
        dict(payload=sample(side=63)),
    ],
)
def test_unresolved_or_invalid(value):
    with pytest.raises(ds.Rejected):
        row(**value)


def test_duplicate_exposure_and_groups_across_versions(tmp_path):
    a = row(exposure=ds.USED)
    first = issue(tmp_path, a)
    b = row(2, split=ds.EVAL, item=1, capture=1, review=1, payload=sample(comment="changed"))
    issues = ds.audit(ds.previous(first.manifest, 12) + (b.record,))
    assert [r.reason for r in issues] == [
        "Duplicate image",
        "Physical item crosses splits",
        "Capture group crosses splits",
        "Review record reused",
    ]
    assert all((r.earlier, r.later) == (1, 2) for r in issues)
    with pytest.raises(ds.Rejected, match="conflicts"):
        issue(tmp_path, b, prior=first.manifest)
    with pytest.raises(ds.Rejected, match="conflicts"):
        issue(tmp_path, a, a)
    close = row(2, payload=sample(74))
    assert ds.audit((a.record, close.record))[0].reason.startswith("Similar")
    multiple = row(2, item=1, capture=1)
    assert not ds.audit((a.record, multiple.record))
    with pytest.raises(ds.Rejected):
        ds.previous(first.manifest, 13)
    with pytest.raises(ds.Rejected):
        issue(tmp_path, multiple, prior=first.manifest, study=13)


@pytest.mark.parametrize(
    "opts",
    [
        dict(authorized=1),
        dict(retain=False),
        dict(approved=None),
        dict(study=False),
        dict(rights=-1),
        dict(days=365),
        dict(days=True),
    ],
)
def test_requires_all_approvals(tmp_path, opts):
    with pytest.raises(ds.Rejected):
        issue(tmp_path, row(), **opts)


def test_manifest_validation_before_reuse(tmp_path, monkeypatch):
    item = row()
    first = issue(tmp_path, item)
    for malformed in (
        b"",
        b"\x80",
        b"[]",
        b"not-json",
        b"[" * 5000,
        first.manifest + b" ",
        b"1" * (ds.MAX_MANIFEST + 1),
    ):
        with pytest.raises(ds.Rejected):
            ds.previous(malformed, 12)
    original = json.loads(first.manifest)[0]
    for patch in (
        {"study": True},
        {"created": "x"},
        {"extra": "private"},
        {"version": "d" * 64},
        {"parent": "x"},
        {"rights_confirmed": 1},
        {"retention_confirmed": False},
        {"approved_by": "*"},
    ):
        with pytest.raises(ds.Rejected):
            ds.previous(ds._serialize([original | patch]), 12)

    def reissued(images):
        part = {k: v for k, v in original.items() if k != "version"}
        part["images"] = images
        return ds._serialize([part | {"version": ds._digest(ds._serialize(part))}])

    for records in (
        [{}],
        [],
        original["images"] * 2,
        [original["images"][0] | {"exposure": ds.TEST}],
    ):
        with pytest.raises(ds.Rejected):
            ds.previous(reissued(records), 12)
    monkeypatch.setattr(uploads, "protected_hashes", lambda: (set(), {item.record.pixels}))
    with pytest.raises(ds.Rejected, match="protected"):
        ds.previous(first.manifest, 12)
    with pytest.raises(uploads.InputRejected):
        row()


def test_expiry_and_tamper(tmp_path, monkeypatch):
    a = row()
    first = issue(tmp_path, a)
    serve = ds.delivery(tmp_path, first)
    with pytest.raises(ds.Rejected):
        issue(tmp_path, replace(a, image=sample()))
    modified = replace(a.record, png=ds._digest(sample()))
    with pytest.raises(ds.Rejected):
        issue(tmp_path, ds.Candidate(modified, sample()))
    with pytest.raises(ds.Rejected):
        issue(tmp_path, replace(a, record=replace(a.record, width=99)))
    later = ds._today() + timedelta(days=30)
    monkeypatch.setattr(ds, "_today", lambda: later)
    assert not serve()
    with pytest.raises(ds.Rejected, match="deadline"):
        ds.previous(first.manifest, 12)


def test_size_bounds(tmp_path, monkeypatch):
    a = row()
    with pytest.raises(ds.Rejected):
        issue(tmp_path)
    with pytest.raises(ds.Rejected):
        issue(tmp_path, *([a] * 13))
    with pytest.raises(ds.Rejected):
        ds.audit((a.record,) * (ds.MAX_LEDGER + 1))
    monkeypatch.setattr(ds, "MAX_TOTAL", len(a.image) - 1)
    with pytest.raises(ds.Rejected):
        issue(tmp_path, a)


def test_protected_authorization_and_deferred_download(tmp_path, station):
    users, _ = station
    a = row()
    with pytest.raises(access.Denied):
        issue(tmp_path, a)
    for role, session in users.items():
        if role == "supervisor":
            continue
        with access.bind(tmp_path, session), pytest.raises(access.Denied):
            issue(tmp_path, a)
    with access.bind(tmp_path, users["supervisor"]):
        version = issue(tmp_path, a)
        deliver = ds.delivery(tmp_path, version)
        assert deliver() == version.archive
        assert json.loads(version.manifest)[0]["approved_by"] == "shift-supervisor"
    access.disable(tmp_path, users["administrator"], "shift-supervisor")
    assert deliver() == b""


def test_new_enrollment_blocks_owner_download(tmp_path, monkeypatch):
    serve = ds.delivery(tmp_path, issue(tmp_path, row()))
    monkeypatch.setattr(access, "protected", lambda root: True)
    assert serve() == b""
