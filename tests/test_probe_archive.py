"""Retention is explicit, encrypted and bound to the private activity chain."""

import os
import time
from pathlib import Path

import pytest
from test_probe_activity import _db, _snapshot, run
from test_probe_activity import station as station
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api

from factoryvision.inference import probe_accounts as ac
from factoryvision.inference import probe_activity as activity
from factoryvision.inference import probe_archive as archive
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows profile protection")


@pytest.fixture
def ready(station, tmp_path, monkeypatch):
    folder = tmp_path / "archives"
    folder.mkdir()
    monkeypatch.setenv(archive.ENVIRONMENT, str(folder))
    monkeypatch.setenv("USERPROFILE", os.environ["LOCALAPPDATA"])
    return (*station, folder)


def rotate(root, owner):
    plan = client.archive_activity(root, owner)
    assert plan and plan.rows
    assert client.archive_activity(root, owner, confirm=plan) == plan
    return plan


def test_read_only_preview_untracked_and_denied_roles(ready, offline_api):
    root, admin, user, reviewer, folder = ready
    before = _snapshot(root, folder)
    empty = client.archive_activity(root, admin)
    assert empty.rows == 0
    assert client.archive_activity(root, admin, confirm=empty) is None
    assert before == _snapshot(root, folder)
    assert client.review_local(root, reviewer) == ()
    before = _snapshot(root, folder)
    plan = client.archive_activity(root, admin)
    assert plan.rows == plan.reviews == 1 and not plan.due
    assert not hasattr(plan, "entries") and str(folder) not in repr(plan)
    for other in (user, reviewer, None, ac.Session(), "administrator"):
        assert client.archive_activity(root, other) is None
        assert client.archive_activity(root, other, confirm=plan) is None
    assert client.archive_activity(root, admin, confirm=True) is None
    ac.logout(admin)
    assert client.archive_activity(root, admin, confirm=plan) is None
    assert before == _snapshot(root, folder) and not offline_api


def test_two_segments_sealed_and_linked_across_reopen(ready, offline_api, monkeypatch):
    root, admin, user, reviewer, folder = ready
    view = run(root, user)
    assert client.review_local(root, reviewer) == view.rows
    before = client.activity_history(root, reviewer)
    requests = _snapshot(root / client.DIRECTORY, root / client.CHECKPOINT.parent)
    plan = rotate(root, admin)
    assert plan.rows == 5 and plan.reviews == 1
    assert requests == _snapshot(root / client.DIRECTORY, root / client.CHECKPOINT.parent)
    raw = archive.target(folder, 1).read_bytes()
    assert b"shift-" not in raw and b"dispatched" not in raw
    payload = archive._dpapi(raw[len(archive._MAGIC) :], decrypt=True)
    assert b"shift-" not in payload and b"dispatched" in payload
    with ac._database(root) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert not db.execute("SELECT * FROM activity_v1").fetchall()
        assert db.execute("SELECT total FROM activity_head").fetchone() == (5,)
        for alias, salt, verifier in db.execute("SELECT alias,salt,verifier FROM accounts"):
            assert all(item not in payload for item in (alias.encode(), salt, verifier))
    after = client.activity_history(root, reviewer)
    assert after.entries == before.entries and after.reviews_left == activity._REVIEWS
    assert after.archived_through == 5 and after.segments[0].account == "shift-owner"
    assert client.archive_activity(root, admin, confirm=plan) is None
    assert client.archive_activity(root, admin).rows == 0
    second = run(root, user, "bright")
    assert len(second.rows) == 2
    assert client.review_local(root, reviewer) == second.rows
    assert rotate(root, admin).number == 2
    assert archive.target(folder, 1).read_bytes() == raw
    monkeypatch.setattr(store, "_observed", {})
    ac.disable(root, admin, "shift-one")
    history = client.activity_history(root, reviewer)
    assert [s.through for s in history.segments] == [5, 9]
    assert [e.number for e in history.entries] == list(range(2, 10))
    assert history.entries[0].account == "shift-one" and history.entries[-1].slot == 2
    assert submissions(offline_api) == 2


def test_due_policy_does_not_move_data_without_confirmation(ready, monkeypatch):
    root, admin, _, reviewer, folder = ready
    assert client.review_local(root, reviewer) == ()
    history = client.activity_history(root, reviewer)
    start = history.entries[0].utc_seconds
    for offset, due in [(90 * 86400 - 1, False), (90 * 86400, True), (91 * 86400, True)]:
        monkeypatch.setattr(time, "time", lambda offset=offset: start + offset)
        assert history.due is due
        assert client.archive_activity(root, admin).due is due
    monkeypatch.setattr(time, "time", lambda: start)
    monkeypatch.setattr(activity, "_REVIEWS", 51)
    assert history.due and client.archive_activity(root, admin).due
    assert not list(folder.iterdir())
    monkeypatch.setattr(activity, "_REVIEWS", 1)
    assert client.review_local(root, reviewer) is None
    rotate(root, admin)
    assert client.review_local(root, reviewer) == ()
    assert len(client.activity_history(root, reviewer).entries) == 2


@pytest.mark.parametrize("change", ["new-row", "destination", "occupied", "busy", "reference"])
def test_stale_preview_and_competing_use_never_publish(ready, tmp_path, monkeypatch, change):
    root, admin, _, reviewer, folder = ready
    assert client.review_local(root, reviewer) == ()
    plan = client.archive_activity(root, admin)
    if change == "new-row":
        assert client.review_local(root, reviewer) == ()
    elif change == "destination":
        alternate = tmp_path / "other"
        alternate.mkdir()
        monkeypatch.setenv(archive.ENVIRONMENT, str(alternate))
    elif change == "occupied":
        archive.target(folder, 1).write_bytes(b"keep")
    elif change == "busy":
        monkeypatch.setattr(client, "_CAPACITY", type(client._CAPACITY)(0))
    else:
        monkeypatch.setenv(audit.REFERENCE_ENVIRONMENT, str(tmp_path / "ref"))
    before = _snapshot(tmp_path)
    assert client.archive_activity(root, admin, confirm=plan) is None
    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize(
    "setting", ["missing", "relative", "workspace", "profile", "audit", "absent"]
)
def test_private_storage_must_be_separate(ready, tmp_path, monkeypatch, setting):
    root, admin, _, reviewer, folder = ready
    assert client.review_local(root, reviewer) == ()
    if setting == "missing":
        monkeypatch.delenv(archive.ENVIRONMENT)
    elif setting == "audit":
        monkeypatch.setenv(audit.ENVIRONMENT, str(folder))
        with pytest.raises(ac.Denied):
            archive.directory(root)
    else:
        values = {
            "relative": "relative",
            "workspace": root,
            "profile": Path(os.environ["USERPROFILE"]),
            "absent": tmp_path / "absent",
        }
        monkeypatch.setenv(archive.ENVIRONMENT, str(values[setting]))
    assert client.archive_activity(root, admin) is None and not list(folder.iterdir())


def test_ram_disk_never_accepts_activity_even_after_preview(ready, monkeypatch):
    root, admin, _, reviewer, folder = ready
    assert client.review_local(root, reviewer) == ()
    plan = client.archive_activity(root, admin)
    assert plan and plan.rows == 1
    before = _snapshot(root, folder)
    with monkeypatch.context() as patch:
        # Windows reports DRIVE_RAMDISK. The general local journal accepts it.
        patch.setattr(archive.ctypes.windll.kernel32, "GetDriveTypeW", lambda anchor: 6)
        assert client.archive_activity(root, admin) is None
        assert client.archive_activity(root, admin, confirm=plan) is None
    assert _snapshot(root, folder) == before
    assert client.archive_activity(root, admin) == plan


@pytest.mark.parametrize("fault", ["protect", "flush", "readback", "decode", "receipt", "revoked"])
def test_failed_transfer_preserves_every_live_row(ready, monkeypatch, fault):
    root, admin, _, reviewer, folder = ready
    assert client.review_local(root, reviewer) == ()
    plan = client.archive_activity(root, admin)
    before = _db(root).read_bytes()
    prior = client.activity_history(root, reviewer)
    original = archive._dpapi
    publish = archive.write

    def transform(data, *, decrypt):
        if not decrypt and fault == "protect":
            raise OSError("unavailable")
        if decrypt and fault == "readback":
            return b"mismatch"
        return original(data, decrypt=decrypt)

    def fail(*args, **kwargs):
        raise OSError("unavailable")

    def write(*args):
        value = publish(*args)
        if fault == "revoked":
            ac.logout(admin)
        return b"x" * 32 if fault == "receipt" else value

    with monkeypatch.context() as patch:
        patch.setattr(archive, "_dpapi", transform)
        patch.setattr(archive, "write", write)
        if fault == "flush":
            patch.setattr(os, "fsync", fail)
        if fault == "decode":
            patch.setattr(archive, "load", fail)
        assert client.archive_activity(root, admin, confirm=plan) is None
    assert _db(root).read_bytes() == before
    assert client.activity_history(root, reviewer) == prior
    if fault == "protect":
        assert not list(folder.iterdir())
    else:
        saved = _snapshot(folder)
        assert saved and client.archive_activity(root, admin, confirm=plan) is None
        assert _snapshot(folder) == saved


@pytest.mark.parametrize(
    "damage", ["missing", "wrong-user", "truncate", "swap", "tamper", "hardlink", "receipt", "drop"]
)
def test_archive_damage_never_returns_partial_names_or_admits_work(
    ready, monkeypatch, offline_api, damage
):
    root, admin, user, reviewer, folder = ready
    view = run(root, user)
    rotate(root, admin)
    client.review_local(root, reviewer)
    rotate(root, admin)
    target = archive.target(folder, 1)
    raw = target.read_bytes()
    if damage == "missing":
        target.rename(folder / "retained")
    elif damage == "wrong-user":

        def locked(*a, **kw):
            raise ac.Denied()

        monkeypatch.setattr(archive, "_dpapi", locked)
    elif damage == "hardlink":
        os.link(target, folder / "another")
    elif damage == "receipt":
        with ac._database(root, write=True) as db:
            db.execute("UPDATE activity_archives SET stamp=stamp-1 WHERE number=1")
    elif damage == "drop":
        with ac._database(root, write=True) as db:
            db.execute("DELETE FROM activity_archives WHERE number=1")
    else:
        target.write_bytes(
            {
                "truncate": raw[:-1],
                "swap": archive.target(folder, 2).read_bytes(),
                "tamper": raw[:-1] + bytes([raw[-1] ^ 1]),
            }[damage]
        )
    before = _snapshot(root, folder)
    assert client.activity_history(root, reviewer) is None
    assert client.archive_activity(root, admin) is None
    assert finish(client.CheckRun(root, view, ("bright",), session=user)).blocked
    assert submissions(offline_api) == 1 and _snapshot(root, folder) == before


def test_no_automatic_rotation_and_last_file_is_never_reused(ready):
    root, admin, _, reviewer, folder = ready
    for number in range(1, archive.MAX_FILES + 1):
        assert client.review_local(root, reviewer) == ()
        assert rotate(root, admin).number == number
    assert client.review_local(root, reviewer) == ()
    before = _snapshot(root, folder)
    assert client.archive_activity(root, admin) is None
    history = client.activity_history(root, reviewer)
    assert (
        len(history.segments) == archive.MAX_FILES and len(history.entries) == archive.MAX_FILES + 1
    )
    assert _snapshot(root, folder) == before


def test_independent_history_and_copy_do_not_rotate(ready, tmp_path, monkeypatch):
    root, admin, user, reviewer, folder = ready
    ext = tmp_path / "log"
    copy = tmp_path / "copy"
    ext.mkdir()
    copy.mkdir()
    audit.prepare(ext, root)
    monkeypatch.setenv(audit.ENVIRONMENT, str(ext))
    run(root, user, external=ext)
    assert client.verify_history(root, session=reviewer).status == "consistent"
    (copy / audit.FILENAME).write_bytes((ext / audit.FILENAME).read_bytes())
    original = _snapshot(ext, copy, root / client.DIRECTORY)
    rotate(root, admin)
    monkeypatch.setenv(audit.REFERENCE_ENVIRONMENT, str(copy))
    check = client.verify_history(root, session=reviewer, compare=True)
    assert check.status == "consistent" and check.reference_count == 3
    assert client.activity_history(root, reviewer).entries[-1].action == "compare"
    assert client.archive_activity(root, admin) is None
    assert _snapshot(ext, copy, root / client.DIRECTORY) == original


@pytest.mark.parametrize("audited", [False, True])
def test_unfinished_work_cannot_be_archived_or_recovered_by_admin(
    ready, monkeypatch, tmp_path, audited
):
    root, admin, _, _, folder = ready
    ext = None
    if audited:
        ext = tmp_path / "independent"
        ext.mkdir()
        audit.prepare(ext, root)
        monkeypatch.setenv(audit.ENVIRONMENT, str(ext))
    path, key, seals = client._journal(root, None, create=True, audit_dir=ext)
    with store.open_store(path, key, checkpoint=seals) as ledger:
        ledger.save(store.Record(1, "reference"))
    before = _snapshot(tmp_path)
    assert client.archive_activity(root, admin) is None
    assert _snapshot(tmp_path) == before and not list(folder.iterdir())


def test_disk_failure_and_restore_of_exact_private_copy(ready):
    root, admin, _, reviewer, folder = ready
    client.review_local(root, reviewer)
    rotate(root, admin)
    before = client.activity_history(root, reviewer)
    path = archive.target(folder, 1)
    original = path.read_bytes()
    path.write_bytes(b"partial")
    assert client.activity_history(root, reviewer) is None
    path.write_bytes(original)
    assert client.activity_history(root, reviewer) == before
