"""Only generated images, disposable grants and independently held example receipts."""

import json
from datetime import timedelta
from hashlib import sha256

import pytest
from test_dataset_builder import issue, row
from test_inspection_access import station as station

from factoryvision.app import dataset_versioning_example as example
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_versioning as service
from factoryvision.inference import inspection_access as access

ONE = "7 1 4 7"
BOTH = "9 2 4 8\n" + ONE


def options(proposal, parent=None, previous=None, codes=ONE):
    return dict(
        study=12,
        receipt=proposal.version,
        parent=parent,
        authorized=True,
        retain=True,
        confirmed=True,
        rights=23,
        previous=previous,
        codes=codes,
    )


def seal(root, proposal, **params):
    return service.record(root, proposal.manifest, approved=True, **params)


def test_later_manifest_rebuilds_every_original_without_forward_disclosure(tmp_path, monkeypatch):
    first = issue(tmp_path, row(), days=180)
    one = seal(tmp_path, first, **options(first))
    assert one.manifest is None
    with pytest.raises(ds.Rejected):
        service.delivery(tmp_path, one, manifest=True)
    today = ds._today()
    monkeypatch.setattr(ds, "_today", lambda: today + timedelta(days=4))
    second = issue(tmp_path, row(2, source=9, split=ds.CAL), prior=first.manifest, days=90)
    two = seal(tmp_path, second, **options(second, first.version, one.receipt, BOTH))
    third = issue(tmp_path, row(3, split=ds.EVAL), prior=second.manifest)
    three = seal(tmp_path, third, **options(third, second.version, two.receipt, BOTH))
    assert len({one.receipt, two.receipt, three.receipt}) == 3
    for target, (original, pinned, previous, codes) in enumerate(
        (
            (first, one, None, ONE),
            (second, two, one.receipt, ONE + "\r\n9 2 4 8\r\n"),
            (third, three, two.receipt, BOTH),
        ),
        1,
    ):
        checked = service.reproduce(
            tmp_path,
            third.manifest,
            target=target,
            expected=pinned.receipt,
            **options(third, second.version, previous, codes),
        )
        assert checked.deadline == third.deadline
        assert checked.manifest == original.manifest
        assert checked.provenance == pinned.provenance
        assert sha256(checked.provenance).hexdigest() == pinned.receipt
        data = json.loads(checked.provenance)
        assert data["manifest_sha256"] == sha256(original.manifest).hexdigest()
        assert len(data["revisions"]) == checked.revision == checked.count == target
        assert data["revisions"][-1]["version"] == original.version
        assert data["sources"][0] == dict(source=7, release=1, transform=4, mapping=7)
        assert [r["source"] for r in data["sources"]] == ([7] if target == 1 else [7, 9])
        assert not any(
            data[k]
            for k in (
                "approval_authenticated",
                "rights_verified",
                "training_allowed",
                "evaluation_allowed",
            )
        )
        assert all(
            k not in checked.provenance
            for k in (b"preview", b"approved_by", b"images", b"Dent", row().record.png.encode())
        )
        assert service.delivery(tmp_path, checked, manifest=True)() == original.manifest
        assert service.delivery(tmp_path, checked)() == checked.provenance
        assert "preview" not in repr(checked)
    assert not list(tmp_path.iterdir())


def test_independent_anchors_and_original_prior_mappings_required(tmp_path):
    a = issue(tmp_path, row())
    first = seal(tmp_path, a, **options(a))
    b = issue(tmp_path, row(2, source=9), prior=a.manifest)
    params = options(b, a.version, first.receipt, BOTH)
    second = seal(tmp_path, b, **params)
    verify = dict(**params, target=2, expected=second.receipt)
    for change in (
        dict(receipt=None),
        dict(parent=None),
        dict(confirmed=1),
        dict(authorized=False),
        dict(retain=False),
        dict(rights=24),
        dict(study=13),
        dict(previous=None),
        dict(previous="0" * 64),
        dict(previous=second.receipt),
        dict(codes=BOTH.replace(ONE, "7 3 4 7")),
    ):
        with pytest.raises(ds.Rejected):
            seal(tmp_path, b, **(params | change))
        with pytest.raises(ds.Rejected):
            service.reproduce(tmp_path, b.manifest, **(verify | change))
    with pytest.raises(ds.Rejected):
        service.record(tmp_path, b.manifest, approved=1, **params)
    for change in (
        dict(target=True),
        dict(target=3),
        dict(target=1),
        dict(expected=None),
        dict(expected=""),
        dict(expected=first.receipt),
        dict(expected=second.receipt.upper()),
        dict(codes=BOTH.replace("2 4 8", "1 4 8")),
        dict(codes=BOTH.replace("2 4 8", "2 1 8")),
        dict(codes=BOTH.replace("2 4 8", "2 4 9")),
    ):
        with pytest.raises(ds.Rejected):
            service.reproduce(tmp_path, b.manifest, **(verify | change))
    for raw in [
        a.manifest,
        b.manifest + b" ",
        b.manifest.replace(a.version.encode(), b"0" * 64),
        b"[]",
    ]:
        with pytest.raises(ds.Rejected):
            service.reproduce(tmp_path, raw, **verify)
    # A legitimate alternate head with the same revision and counts cannot reuse the old receipt.
    other = issue(tmp_path, row(2, source=9, split=ds.CAL), prior=a.manifest)
    with pytest.raises(ds.Rejected, match="blocked"):
        service.reproduce(tmp_path, other.manifest, **(verify | dict(receipt=other.version)))


@pytest.mark.parametrize(
    "text",
    [
        None,
        7,
        "",
        "7 1 2 0",
        "07 1 1 1",
        "7 1 2 3 4",
        "7 1 2",
        "7 1 2 1000000000",
        "7 1 2 ٣",
        "7  1 4 7",
        ONE + "\n" + ONE,
        BOTH,
        "8 1 4 7",
        "x" * (service.MAX_CODES + 1),
        "7 1 2 3\n\n",
        "private notes",
    ],
)
def test_only_exact_source_set_and_bounded_numeric_references(text):
    with pytest.raises(ds.Rejected, match="four positive"):
        service._records(text, {7})


def test_entire_history_controls_rights_and_download_deadline(tmp_path, monkeypatch):
    first = issue(tmp_path, row(), days=180)
    receipt = seal(tmp_path, first, **options(first))
    changed = issue(tmp_path, row(2), rights=44, prior=first.manifest)
    restored = issue(tmp_path, row(3), prior=changed.manifest)
    with pytest.raises(ds.Rejected, match="Rights differ"):
        service.reproduce(
            tmp_path,
            restored.manifest,
            target=1,
            expected=receipt.receipt,
            **options(restored, changed.version),
        )
    current = issue(tmp_path, row(2), prior=first.manifest)
    params = dict(**options(current, first.version), target=1, expected=receipt.receipt)
    result = service.reproduce(tmp_path, current.manifest, **params)
    calls = [service.delivery(tmp_path, result, manifest=flag) for flag in (True, False)]
    assert all(call() for call in calls)
    later = ds._today() + timedelta(days=30)
    monkeypatch.setattr(ds, "_today", lambda: later)
    assert not any(call() for call in calls)
    with pytest.raises(ds.Rejected, match="deadline"):
        service.reproduce(tmp_path, current.manifest, **params)


def test_deferred_export_and_revocation(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["supervisor"]):
        first = issue(tmp_path, row())
        receipt = seal(tmp_path, first, **options(first))
        assert b"shift-supervisor" not in receipt.provenance
        params = dict(**options(first), target=1, expected=receipt.receipt)
        result = service.reproduce(tmp_path, first.manifest, **params)
        calls = [service.delivery(tmp_path, result, manifest=flag) for flag in (True, False)]
        assert all(call() for call in calls)
    for name, user in users.items():
        if name != "supervisor":
            with access.bind(tmp_path, user), pytest.raises(access.Denied):
                service.reproduce(tmp_path, first.manifest, **params)
    access.disable(tmp_path, users["administrator"], "shift-supervisor")
    assert not any(call() for call in calls)


def test_enrollment_cancels_pending_owner_download(tmp_path, monkeypatch):
    first = issue(tmp_path, row())
    deliver = service.delivery(tmp_path, seal(tmp_path, first, **options(first)))
    monkeypatch.setattr(access, "protected", lambda root: True)
    assert deliver() == b""


def test_practice_replay_fails_closed(monkeypatch):
    monkeypatch.setattr(ds, "build", lambda *a, **kw: pytest.fail("study creation"))
    assert [v.total for v in example.rehearse(example.CLEAN)] == [2, 6]
    for case in (*example.CASES[1:], "unknown"):
        with pytest.raises(ds.Rejected):
            example.rehearse(case)
