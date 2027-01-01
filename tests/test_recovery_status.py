"""Generated stations only. Every check must leave the evidence intact."""

import secrets

import pytest
from test_inspection_access import station as station
from test_inspection_backup import contents, create, record
from test_inspection_backup import paths as paths

from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import recovery_status as status


@pytest.fixture
def activated(tmp_path, station, paths):
    users, _ = station
    path, dest, key = paths
    record(tmp_path, users)
    point = create(tmp_path, users, path, key)
    fresh = secrets.token_urlsafe(27)
    backup.restore(dest, path, key, point.fingerprint, fresh, confirmed=True)
    return dest, path, key, point.fingerprint, fresh


def test_confirmation_loss_and_ordinary_login(activated):
    dest, path, key, fingerprint, password = activated
    before = contents(dest), path.read_bytes()
    assert status.compare(dest, path, key, fingerprint) == "complete"
    assert before == (contents(dest), path.read_bytes())
    with pytest.raises(access.Denied):
        access.login(dest, "shift-supervisor", password)
    with access.bind(dest, access.login(dest, "shift-admin", password)):
        before = contents(dest)
        result = status.inspect(dest)
        assert result.status == "complete" and result.activated
        assert result.data_match and result.access_match
        assert result.counts == (("administrator", 1, 0), *((r, 0, 1) for r in access.ROLES))
        for value in (str(dest), fingerprint[:16], "shift-", password, key.hex(), "LOT-007"):
            assert value not in repr(result)
        assert status.compare(dest, path, key, fingerprint) == "complete"
        assert before == contents(dest)


def test_absent_restore_and_non_administrator(tmp_path, station, monkeypatch):
    users, _ = station
    monkeypatch.setattr(backup.snapshot, "capture", lambda *_: pytest.fail("unexpected read"))
    with pytest.raises(access.Denied):
        status.inspect(tmp_path)
    for role, session in users.items():
        with access.bind(tmp_path, session):
            if role == "administrator":
                assert status.inspect(tmp_path) == status.Report("not_restored")
            else:
                with pytest.raises(access.Denied):
                    status.inspect(tmp_path)


def test_live_grant_checked_after_readback(activated, monkeypatch):
    dest, _, _, _, password = activated
    session = access.login(dest, "shift-admin", password)
    capture = backup.snapshot.capture

    def revoke(*args):
        yield from capture(*args)
        access.logout(session)

    with access.bind(dest, session):
        monkeypatch.setattr(backup.snapshot, "capture", revoke)
        with pytest.raises(backup.Unavailable):
            status.inspect(dest)


def test_consecutive_access_and_data_changes(activated):
    dest, path, key, fp, password = activated
    admin = access.login(dest, "shift-admin", password)
    access.provision(dest, admin, "shift-operator", "operator", password, replace=True)
    with access.bind(dest, admin):
        result = status.inspect(dest)
        assert result.status == "access_changed" and result.data_match and not result.access_match
        assert ("operator", 1, 0) in result.counts
    assert status.compare(dest, path, key, fp) == "access_changed"
    record(dest, {"operator": access.login(dest, "shift-operator", password)})
    access.disable(dest, admin, "shift-operator")
    with access.bind(dest, admin):
        result = status.inspect(dest)
        assert result.status == "data_changed" and result.access_match and not result.data_match
    assert status.compare(dest, path, key, fp) == "data_changed"


def test_locked_destination_and_rejected_journal(tmp_path, station, paths, monkeypatch):
    path, dest, key = paths
    users, _ = station
    record(tmp_path, users)
    with vault.open_station(tmp_path) as (_, state):
        for _ in range(access.MAX_EVENTS):
            access._event(state, "shift-supervisor", "login", "ok")
    fp = create(tmp_path, users, path, key).fingerprint
    password = secrets.token_urlsafe(27)

    def stop(*args):
        raise OSError("private")

    with monkeypatch.context() as patch:
        patch.setattr(backup.snapshot, "capture", stop)
        with pytest.raises(backup.Unavailable):
            backup.restore(dest, path, key, fp, password, confirmed=True)
    with pytest.raises(access.Denied):
        access.login(dest, "shift-admin", password)
    before = contents(dest)
    assert status.compare(dest, path, key, fp) == "interrupted"
    journal = (dest / vault.FILE).with_name(vault.FILE.name + "-journal")
    journal.write_bytes(b"synthetic")
    with pytest.raises(backup.Unavailable):
        status.compare(dest, path, key, fp)
    assert before == contents(dest) and journal.read_bytes() == b"synthetic"


def test_legacy_requires_the_correct_archive_and_audit_suffix(activated, tmp_path):
    dest, path, key, fp, password = activated
    with vault.open_station(dest) as (_, state):
        del state["restore_receipt"]
    with access.bind(dest, access.login(dest, "shift-admin", password)):
        assert status.inspect(dest).status == "unconfirmed"
        assert status.compare(dest, path, key, fp) == "complete"
    for params in (
        (dest, path, key, "0" * 64),
        (dest, path, bytes(32), fp),
        (tmp_path, path, key, fp),
        (dest.parent / "missing", path, key, fp),
    ):
        with pytest.raises(backup.Unavailable):
            status.compare(*params)
    assert not (dest.parent / "missing").exists()
    with vault.open_station(dest) as (_, state):
        state["events"].pop(0)
    with pytest.raises(backup.Unavailable):
        status.compare(dest, path, key, fp)


def test_full_history_does_not_confuse_older_restore():
    original = [[i, "old", "login", "ok", ""] for i in range(access.MAX_EVENTS)]
    original[1][2] = "backup.restore"
    event = [access.MAX_EVENTS, "admin", "backup.restore", "ok", "f" * 16]
    assert status._after_copy(original[1:] + [event], original) == [event]
    assert not status._after_copy(original, original)
    assert status._after_copy([event] * access.MAX_EVENTS, original) is None


def test_unknown_or_truncated_receipt_is_not_legacy(activated):
    dest, path, key, fp, password = activated
    with access.bind(dest, access.login(dest, "shift-admin", password)):
        for changes in ({"version": 2}, {"activated": True}, {"access": "invalid"}, {}):
            with vault.open_station(dest) as (_, state):
                initial = state["restore_receipt"].copy()
                state["restore_receipt"].update(changes)
                if not changes:
                    del state["restore_receipt"]["deadline"]
            with pytest.raises(backup.Unavailable):
                status.inspect(dest)
            with pytest.raises(backup.Unavailable):
                status.compare(dest, path, key, fp)
            with vault.open_station(dest) as (_, state):
                state["restore_receipt"] = initial


def test_retention_and_incomplete_evidence(activated, monkeypatch):
    dest, path, key, fp, password = activated
    with access.bind(dest, access.login(dest, "shift-admin", password)):
        with vault.open_station(dest, readonly=True) as (_, state):
            deadline = state["restore_receipt"]["deadline"]
        with monkeypatch.context() as patch:
            patch.setattr(backup, "_now", lambda: deadline)
            assert status.inspect(dest).status == "expired"
            with pytest.raises(backup.Unavailable):
                status.compare(dest, path, key, fp)
        with vault.open_station(dest) as (_, state):
            state["recovery"][-1] = fp[:16] + "a" * 48
        with pytest.raises(backup.Unavailable):
            status.inspect(dest)
        with vault.open_station(dest) as (_, state):
            state["recovery"][-1] = fp
            state["events"] = [e for e in state["events"] if e[2] != "backup.restore"]
        assert status.inspect(dest).status == "unconfirmed"
        assert status.compare(dest, path, key, fp) == "unconfirmed"
        with vault.open_station(dest) as (_, state):
            state["migration"] = {"phase": "complete"}
        assert status.inspect(dest).status == "migration"
        with pytest.raises(backup.Unavailable):
            status.compare(dest, path, key, fp)


def test_scan_authenticates_actual_parts_even_when_headers_still_match(activated):
    dest, path, key, fp, password = activated
    with access.bind(dest, access.login(dest, "shift-admin", password)):
        with vault.open_station(dest) as (db, _):
            db.execute("UPDATE sealed SET data=? WHERE kind='history'", (b"damaged",))
        before = contents(dest)
        with pytest.raises(backup.Unavailable):
            status.inspect(dest)
        with pytest.raises(backup.Unavailable):
            status.compare(dest, path, key, fp)
        assert before == contents(dest)
