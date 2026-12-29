"""Private attribution using fabricated accounts and the existing synthetic worker fixture."""

import json
import secrets
import sqlite3
import sys
import time
from threading import Event

import pytest
from test_probe_accounts import create
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api

from factoryvision import probe_accounts as console
from factoryvision import probe_audit as cli
from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_activity as activity
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker


def _db(root):
    return root / accounts.DIRECTORY / "accounts.sqlite3"


@pytest.fixture
def station(tmp_path, offline_api, monkeypatch):
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.setattr(store, "_observed", {})
    password = secrets.token_urlsafe(27)
    accounts.initialize(root, "shift-owner", password)
    admin = accounts.login(root, "shift-owner", password)
    first = create(root, admin, "operator", "shift-one")
    reviewer = create(root, admin, "supervisor", "shift-review")
    return root, admin, first, reviewer


def run(root, operator, condition="dim", external=None):
    ready = finish(client.CheckRun(root, session=operator, audit_dir=external))
    assert not ready.blocked
    return finish(client.CheckRun(root, ready, (condition,), session=operator, audit_dir=external))


def _snapshot(*bases):
    return {
        p: (p.stat().st_mtime_ns, p.read_bytes())
        for base in bases
        for p in base.rglob("*")
        if p.is_file()
    }


def test_identity_order_privacy_role_change_and_revocation(station, offline_api, monkeypatch):
    root, admin, first, reviewer = station
    before = _db(root).read_bytes()
    assert client.activity_history(root, reviewer) == activity.History((), 0)
    for actor in (None, admin, first, accounts.Session(), "shift-review"):
        assert client.activity_history(root, actor) is None
    assert before == _db(root).read_bytes() and not offline_api
    second = create(root, admin, "operator", "shift-two")
    assert run(root, first).rows[0].state == "succeeded"
    assert run(root, second, "bright").rows[1].state == "succeeded"
    accounts.disable(root, admin, "shift-two")
    accounts.provision(
        root, admin, "shift-one", "supervisor", secrets.token_urlsafe(26), replace=True
    )
    assert client.activity_history(root, first) is None
    assert len(client.review_local(root, reviewer)) == 2
    snap = _snapshot(root)
    history = client.activity_history(root, reviewer)
    assert history.earlier == 0
    assert [(e.account, e.action, e.slot) for e in history.entries] == [
        ("shift-one", "reserved", 1),
        ("shift-one", "dispatched", 1),
        ("", "succeeded", 1),
        ("shift-two", "reserved", 2),
        ("shift-two", "dispatched", 2),
        ("", "succeeded", 2),
        ("shift-review", "review", 2),
    ]
    assert [e.role for e in history.entries[:3]] == ["operator", "operator", "system"]
    assert all(0 < e.utc_seconds <= int(time.time()) for e in history.entries)
    assert history.entries[3].pattern == "bright" and history.entries[-1].outcome == "read"
    assert "shift-one" not in repr(history)
    assert submissions(offline_api) == 2 and snap == _snapshot(root)
    for path, (_, data) in snap.items():
        if path != _db(root):
            assert b"shift-" not in data
    with accounts._database(root) as db:
        raw = db.execute("SELECT * FROM activity_v1").fetchall()
        assert "shift-" not in repr(raw) and all(len(r[2]) in (0, 32) for r in raw)
    # A new process has no old session. The disabled user's historical label is retained.
    monkeypatch.setattr(store, "_observed", {})
    password = secrets.token_urlsafe(25)
    accounts.change_password(root, reviewer, password)
    assert client.activity_history(root, reviewer) is None
    assert client.activity_history(root, accounts.login(root, "shift-review", password)) == history


@pytest.mark.parametrize("charged", [False, True])
def test_cancel_is_distinct_from_automatic_outcome_and_repeats(station, monkeypatch, charged):
    root, _, user, reviewer = station
    started = Event()
    release = Event()

    def worker(condition, cancel, charge, *, deadline):
        if charged:
            assert charge()
        started.set()
        release.wait(5)
        return probe_worker.Outcome("cancelled")

    monkeypatch.setattr(probe_worker, "run", worker)
    path, key, seals = client._journal(root, None, create=True)
    with service.supervise(
        path, key, checkpoint=seals, scope=service.Scope(1, ("dim",)), session=user
    ) as owner:
        try:
            owner.submit(1, "dim")
            assert started.wait(3)
            assert owner.submit(1, "dim").slot == 1
            assert owner.cancel(1).state == "cancelling"
            assert owner.cancel(1).state == "cancelling"
        finally:
            release.set()
    events = client.activity_history(root, reviewer).entries
    assert [e.action for e in events] == [
        "reserved",
        *(["dispatched"] if charged else []),
        "cancelling",
        "cancelled",
    ]
    assert events[-2].account == "shift-one" and events[-1].role == "system"


def test_signout_cannot_impersonate_a_cancellation(station, monkeypatch):
    root, _, user, reviewer = station

    def worker(condition, cancel, charge, frame, *, deadline):
        accounts.logout(user)
        assert not charge()
        return probe_worker.Outcome("cancelled")

    monkeypatch.setattr(probe_worker, "run", worker)
    run(root, user)
    events = client.activity_history(root, reviewer).entries
    assert [(e.action, e.role) for e in events] == [
        ("reserved", "operator"),
        ("cancelled", "system"),
    ]


def test_legacy_baseline_and_recovery_never_invent_an_actor(tmp_path, offline_api):
    root = tmp_path / "old"
    root.mkdir()
    run(root, None)
    path, key, seals = client._journal(root, None, create=False)
    with store.open_store(path, key, checkpoint=seals) as log:
        log.save(store.Record(2, "bright"))
    assert not _db(root).exists()
    password = secrets.token_urlsafe(24)
    accounts.initialize(root, "admin", password)
    admin = accounts.login(root, "admin", password)
    user = create(root, admin, "operator")
    reviewer = create(root, admin, "supervisor")
    assert client.activity_history(root, reviewer) == activity.History((), 2)
    assert finish(client.CheckRun(root, session=user)).rows[1].state == "interrupted"
    history = client.activity_history(root, reviewer)
    assert history.earlier == 2 and len(history.entries) == 1
    row = history.entries[0]
    assert (row.slot, row.action, row.account, row.role) == (2, "interrupted", "", "system")


def test_review_compare_and_failed_verification_never_modify_originals(
    station, tmp_path, monkeypatch, offline_api
):
    root, admin, user, reviewer = station
    profile = tmp_path / "profile"
    profile.mkdir()
    for key in ("LOCALAPPDATA", "USERPROFILE"):
        monkeypatch.setenv(key, str(profile))
    ext = tmp_path / "external"
    ref = tmp_path / "copy"
    ext.mkdir()
    ref.mkdir()
    audit.prepare(ext, root)
    monkeypatch.setenv(audit.ENVIRONMENT, str(ext))
    assert run(root, user, external=ext).rows[0].state == "succeeded"
    (ref / audit.FILENAME).write_bytes((ext / audit.FILENAME).read_bytes())
    original = _snapshot(
        ext, ref, root / client.DIRECTORY, profile, root / client.CHECKPOINT.parent
    )
    for actor in (None, user, admin):
        assert client.verify_history(root, session=actor).reason == "access"
    assert client.verify_history(root, session=reviewer).status == "consistent"
    assert client.verify_history(root, session=reviewer, compare=True).status == "unverified"
    monkeypatch.setenv(audit.REFERENCE_ENVIRONMENT, str(ref))
    assert client.verify_history(root, session=reviewer, compare=True).status == "consistent"
    events = client.activity_history(root, reviewer).entries
    assert [(e.action, e.outcome, e.events, e.covered) for e in events[3:]] == [
        ("verify", "consistent", 3, 0),
        ("compare", "unverified", 0, 0),
        ("compare", "consistent", 3, 3),
    ]
    assert all(e.account == "shift-review" for e in events[3:])
    assert original == _snapshot(
        ext, ref, root / client.DIRECTORY, profile, root / client.CHECKPOINT.parent
    )
    assert b"shift-" not in (ext / audit.FILENAME).read_bytes() and submissions(offline_api) == 1


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM activity_v1 WHERE seq=2",
        "DELETE FROM activity_v1 WHERE seq=4",
        "UPDATE activity_v1 SET stamp=stamp-1 WHERE seq=2",
        "UPDATE activity_v1 SET actor=zeroblob(32) WHERE seq=2",
        "UPDATE activity_head SET total=total-1",
        "UPDATE activity_head SET head=zeroblob(32)",
        "DROP TABLE activity_v1",
    ],
)
def test_corrupt_activity_is_never_partially_shown_or_adopted(station, offline_api, sql):
    root, _, operator, reviewer = station
    view = run(root, operator)
    with accounts._database(root, write=True) as db:
        db.execute(sql)
    before = _snapshot(root)
    assert client.activity_history(root, reviewer) is None
    assert finish(client.CheckRun(root, view, ("dim",), session=operator)).blocked
    assert _snapshot(root) == before and submissions(offline_api) == 1


def test_lost_account_commit_closes_dispatch_and_blocks_reopening(
    station, monkeypatch, offline_api
):
    root, _, operator, reviewer = station
    original = activity._Book.append

    def fail(self, action, **kw):
        original(self, action, **kw)
        if action == "reserved":
            raise sqlite3.OperationalError("simulated write failure")

    with monkeypatch.context() as patch:
        patch.setattr(activity._Book, "append", fail)
        assert run(root, operator).blocked
    assert client.activity_history(root, reviewer) is None
    assert finish(client.CheckRun(root, session=operator)).blocked
    assert submissions(offline_api) == 1
    with accounts._database(root) as db:
        assert db.execute("SELECT action FROM activity_v1").fetchall() == [("baseline",)]
    path, key, seals = client._journal(root, None, create=False)
    assert store.earlier_records(path, key, checkpoint=seals)[0].state == "reserved"


def test_review_capacity_is_bounded_and_leaves_room_for_work(station, monkeypatch):
    root, _, user, reviewer = station
    monkeypatch.setattr(activity, "_REVIEWS", 1)
    assert client.review_local(root, reviewer) == ()
    assert client.review_local(root, reviewer) is None
    assert client.verify_history(root, session=reviewer).reason == "activity"
    assert run(root, user).rows[0].state == "succeeded"
    assert [e.action for e in client.activity_history(root, reviewer).entries] == [
        "review",
        "reserved",
        "dispatched",
        "succeeded",
    ]


def test_recorded_review_does_not_cover_later_work(station):
    root, _, user, reviewer = station
    run(root, user)
    assert len(client.review_local(root, reviewer)) == 1
    run(root, user, "bright")
    events = client.activity_history(root, reviewer).entries
    assert [entry.slot for entry in events if entry.action == "review"] == [1]
    assert len(events) == 7 and events[-1].slot == 2


def test_verified_legacy_snapshot_prevents_silent_rebinding(tmp_path, offline_api, monkeypatch):
    root = tmp_path / "work"
    root.mkdir()
    run(root, None)
    password = secrets.token_urlsafe(27)
    accounts.initialize(root, "admin", password)
    admin = accounts.login(root, "admin", password)
    supervisor = create(root, admin, "supervisor")
    user = create(root, admin, "operator")
    assert len(client.review_local(root, supervisor)) == 1
    assert client.activity_history(root, supervisor).earlier == 1
    path, key, seals = client._journal(root, None, create=False)
    with store.open_store(path, key, checkpoint=seals) as log:
        log.save(store.Record(2, "bright"))
    monkeypatch.setattr(store, "_observed", {})
    assert client.activity_history(root, supervisor) is None
    blocked = finish(client.CheckRun(root, session=user))
    assert blocked.blocked and blocked.problem == "activity"
    assert submissions(offline_api) == 1


def test_console_inspect_and_verify_do_not_export_reviewers(station, monkeypatch, tmp_path, capsys):
    root, admin, user, reviewer = station
    external = tmp_path / "external"
    external.mkdir()
    monkeypatch.chdir(root)
    (tmp_path / "profile").mkdir()
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "profile"))
    monkeypatch.setenv(audit.ENVIRONMENT, str(external))
    audit.prepare(external, root)
    assert not run(root, user, external=external).blocked
    password = secrets.token_urlsafe(26)
    accounts.provision(root, admin, "cli-user", "supervisor", password)
    monkeypatch.setattr(console, "sign_in", lambda base: accounts.login(base, "cli-user", password))
    for action in ("inspect", "verify"):
        monkeypatch.setattr(sys, "argv", ["probe_audit", action])
        assert cli.main() == 0
        output = capsys.readouterr().out
        assert json.loads(output)["event_count"] == 3
        assert "cli-user" not in output and "shift-" not in output and password not in output
    rows = client.activity_history(root, reviewer).entries
    assert [(e.account, e.action, e.events) for e in rows[-2:]] == [
        ("cli-user", "inspect", 3),
        ("cli-user", "verify", 3),
    ]
