"""Exercise the manager with fabricated receipts, observations and disposable roles."""

from dataclasses import replace
from datetime import timedelta

import pytest
from test_dataset_builder import issue, row
from test_inspection_access import station as station

from factoryvision.app import dataset_practice as examples
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_manager as dm
from factoryvision.inference import inspection_access as access


def read_version(root, proposal, parent=None, **options):
    params = dict(study=12, receipt=proposal.version, parent=parent, authorized=True, retain=True)
    return dm.review(root, proposal.manifest, **(params | options))


def test_receipts_bound_to_study_and_entire_unexpired_chain(tmp_path, monkeypatch):
    first = issue(tmp_path, row(), days=90)
    second = issue(
        tmp_path, row(2, split=ds.CAL), row(3, split=ds.EVAL), prior=first.manifest, rights=91
    )
    assert dm.history(None, 12).deadline is None
    assert read_version(tmp_path, first).rows == (row().record,)
    view = read_version(tmp_path, second, first.version)
    assert view.deadline == second.deadline < first.deadline
    assert [(v.number, v.rights, v.total, v.added) for v in view.versions] == [
        (1, 23, 1, 1),
        (2, 91, 3, 2),
    ]
    assert [r.split for r in view.rows] == list(ds.SPLITS)
    assert not list(tmp_path.iterdir())
    for invalid in [
        dict(parent=None),
        dict(parent="b" * 64),
        dict(receipt=first.version),
        dict(study=True),
        dict(study=0),
        dict(study=13),
        dict(receipt="wrong"),
        dict(authorized=1),
        dict(retain=False),
    ]:
        with pytest.raises(ds.Rejected):
            read_version(tmp_path, second, **(dict(parent=first.version) | invalid))
    with pytest.raises(ds.Rejected):
        read_version(tmp_path, replace(first, manifest=b"{}"))
    today = ds._today()
    monkeypatch.setattr(ds, "_today", lambda: today + timedelta(days=30))
    with pytest.raises(ds.Rejected, match="deadline"):
        read_version(tmp_path, second, first.version)


def test_review_role_is_checked_at_service_boundary(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["supervisor"]):
        proposal = issue(tmp_path, row())
        assert read_version(tmp_path, proposal).study == 12
    with pytest.raises(access.Denied):
        read_version(tmp_path, proposal)
    for role, session in users.items():
        if role != "supervisor":
            with access.bind(tmp_path, session), pytest.raises(access.Denied):
                read_version(tmp_path, proposal)


def test_cross_source_transitive_move_changes_only_new_splits(tmp_path):
    a = row(exposure=ds.USED)
    first = issue(tmp_path, a)
    b = row(2, capture=1, split=ds.CAL, source=11)
    c = row(3, item=2, split=ds.EVAL, source=15)
    prior = (a.record,)
    draft = (b.record, c.record)
    assert dm.group(prior, draft, 3) == dm.Group((1,), (2, 3), (ds.DEV,))
    for number in [1, 0, False, 4, -1]:
        with pytest.raises(ds.Rejected):
            dm.group(prior, draft, number)
    with pytest.raises(ds.Rejected, match="rights"):
        dm.move(prior, draft, 3, ds.DEV, permitted=1)
    for target in [ds.CAL, ds.EVAL, "other"]:
        with pytest.raises(ds.Rejected):
            dm.move(prior, draft, 2, target, permitted=True)
    with pytest.raises(ds.Rejected, match="conflicts"):
        issue(tmp_path, b, c, prior=first.manifest)
    updated = dm.move(prior, draft, 3, ds.DEV, permitted=True)
    assert updated == tuple(replace(r, split=ds.DEV) for r in draft)
    assert not ds.audit(prior + updated)
    second = issue(
        tmp_path, replace(b, record=updated[0]), replace(c, record=updated[1]), prior=first.manifest
    )
    assert read_version(tmp_path, second, first.version).rows == prior + updated
    assert ds.previous(first.manifest, 12) == prior
    assert [r.split for r in draft] == [ds.CAL, ds.EVAL]


def test_conflicting_parents_and_review_or_exposure_constraints_cannot_be_overridden():
    prior = (row().record, row(2, split=ds.CAL).record)
    bridge = (row(3, item=1, capture=2).record,)
    assert dm.group(prior, bridge, 3) == dm.Group((1, 2), (3,), ())
    for exposure in [ds.UNKNOWN, ds.USED, ds.TEST]:
        assert not dm.group((), (replace(bridge[0], exposure=exposure),), 1).destinations
    one = row(2, method=ds.ONE).record
    assert dm.group((), (one,), 1).destinations == (ds.CAL,)
    with pytest.raises(ds.Rejected):
        dm.move((), (one,), 1, ds.EVAL, permitted=True)
    # Item 2 and capture 2 are distinct namespaces.
    assert dm.group((), (one, replace(bridge[0], capture=3)), 2).draft == (2,)


def test_cross_encoding_duplicate_also_blocks_when_a_digest_changes_column():
    a, b = row().record, row(2).record
    for other in (replace(b, original=a.png), replace(b, png=a.original)):
        assert ds.audit((a, other)) == (ds.Issue(1, 2, "Duplicate image"),)


@pytest.mark.parametrize(
    ("scenario", "reason"),
    [
        (examples.RIGHTS, "rights"),
        (examples.UNKNOWN, "exposure"),
        (examples.ONE, "agreeing reviews"),
    ],
)
def test_unresolved_exercises_do_not_open(scenario, reason):
    with pytest.raises(ds.Rejected, match=reason):
        examples.exercise(scenario)


@pytest.mark.parametrize(
    ("scenario", "reason"),
    [
        (examples.ITEM, "Physical item"),
        (examples.CAPTURE, "Capture group"),
        (examples.REPEAT, "Duplicate image"),
        (examples.SIMILAR, "Similar appearance"),
    ],
)
def test_rehearsal_blocks_conflicting_revisions(scenario, reason):
    ex = examples.exercise(scenario)
    assert any(reason in issue.reason for issue in ds.audit(ex.prior + ex.draft))
    with pytest.raises(ds.Rejected, match="conflicts"):
        examples.revision(scenario, ex.draft)
    if scenario in (examples.ITEM, examples.CAPTURE):
        group = dm.group(ex.prior, ex.draft, 6)
        assert group.draft == (5, 6)
        moved = dm.move(ex.prior, ex.draft, 6, group.destinations[0], permitted=True)
        assert examples.revision(scenario, moved).startswith("practice-")


def test_fabricated_split_is_repeatable_and_cannot_enter_5k(tmp_path):
    ex = examples.exercise(examples.CLEAN)
    assert dm.counts(ex.prior + ex.draft) == dm.Counts(6, 5, 6, 3, 6, 1)
    stamp = examples.revision(examples.CLEAN, ex.draft)
    assert stamp.startswith("practice-") and examples.revision(examples.CLEAN, ex.draft) == stamp
    moved = dm.move(ex.prior, ex.draft, 6, ds.CAL, permitted=True)
    assert examples.revision(examples.CLEAN, moved) != stamp
    with pytest.raises(ds.Rejected):
        examples.revision(examples.CLEAN, ex.draft[:-1] + (ex.prior[0],))
    with pytest.raises(ds.Rejected):
        ds.previous(stamp.encode(), 12)
    with pytest.raises(ds.Rejected):
        issue(tmp_path, *ex.draft)
