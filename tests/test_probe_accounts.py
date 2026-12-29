"""Shared synthetic Demo access. All credentials are disposable and generated in the test."""

import json
import secrets
import sys
from unittest.mock import Mock

import pytest
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api

from factoryvision import probe_accounts as console
from factoryvision import probe_audit as cli
from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store


@pytest.fixture
def admin(tmp_path):
    password = secrets.token_urlsafe(24)
    accounts.initialize(tmp_path, "owner", password)
    return accounts.login(tmp_path, "owner", password)


def create(root, admin, role, alias=None):
    password = secrets.token_urlsafe(24)
    user = alias or role
    accounts.provision(root, admin, user, role, password)
    return accounts.login(root, user, password)


def test_enrollment_secrets_and_fixed_permissions(tmp_path, admin):
    password = secrets.token_urlsafe(24)
    assert accounts.protected(tmp_path)
    assert accounts.identity(tmp_path, admin) == ("owner", "administrator")
    accounts.provision(tmp_path, admin, "user-1", "operator", password)
    with pytest.raises(accounts.Denied):
        accounts.initialize(tmp_path, "new", password)
    with pytest.raises(accounts.Denied):
        accounts.provision(tmp_path, admin, "user-1", "supervisor", password)
    with pytest.raises(accounts.Denied):
        accounts.provision(tmp_path, admin, "new", "administrator", password)
    with pytest.raises(accounts.Denied):
        accounts.disable(tmp_path, admin, "owner")
    with pytest.raises(accounts.Denied):
        accounts.provision(tmp_path, admin, "owner", "operator", password, replace=True)
    user = accounts.login(tmp_path, "user-1", password)
    db = tmp_path / accounts.DIRECTORY / "accounts.sqlite3"
    assert password.encode() not in db.read_bytes()
    assert password not in repr(user) and "user-1" not in repr(user)
    assert accounts.roster(tmp_path, admin) == [
        ("owner", "administrator", 1),
        ("user-1", "operator", 1),
    ]
    for actor in (None, accounts.Session(), "administrator", user):
        with pytest.raises(accounts.Denied):
            accounts.roster(tmp_path, actor)
        with pytest.raises(accounts.Denied):
            accounts.disable(tmp_path, actor, "user-1")
        with pytest.raises(accounts.Denied):
            accounts.provision(tmp_path, actor, "new-1", "operator", password)
    accounts.require(tmp_path, user, "operator")
    with pytest.raises(accounts.Denied):
        accounts.require(tmp_path, user, "supervisor")


@pytest.mark.parametrize("name", ["", "aa", "a/b", "User", "one two", "4start", "x" * 33])
def test_bad_identifiers_do_not_provision(tmp_path, name):
    with pytest.raises(accounts.Denied):
        accounts.initialize(tmp_path, name, secrets.token_urlsafe(24))
    assert not accounts.protected(tmp_path)


@pytest.mark.parametrize("bad", ["", " " * 15, "x" * 14, "x" * 129])
def test_bad_passwords_do_not_provision(tmp_path, bad):
    with pytest.raises(accounts.Denied):
        accounts.initialize(tmp_path, "owner", bad)
    assert not accounts.protected(tmp_path)


def test_failed_attempts_and_expiry(tmp_path, monkeypatch):
    password = secrets.token_urlsafe(24)
    accounts.initialize(tmp_path, "owner", password)
    for name in ("absent", *("owner",) * 5):
        with pytest.raises(accounts.Denied):
            accounts.login(tmp_path, name, secrets.token_urlsafe(24))
    with pytest.raises(accounts.Denied):
        accounts.login(tmp_path, "owner", password)
    later = accounts.time.time() + 61
    monkeypatch.setattr(accounts.time, "time", lambda: later)
    session = accounts.login(tmp_path, "owner", password)
    assert accounts.identity(tmp_path, session)[1] == "administrator"
    expired = accounts.time.monotonic() + accounts.LIFETIME + 1
    monkeypatch.setattr(accounts.time, "monotonic", lambda: expired)
    with pytest.raises(accounts.Denied):
        accounts.identity(tmp_path, session)


def test_replacement_disable_and_logout_invalidate_existing_sessions(tmp_path, admin):
    user = create(tmp_path, admin, "operator")
    password = secrets.token_urlsafe(24)
    accounts.provision(tmp_path, admin, "operator", "supervisor", password, replace=True)
    with pytest.raises(accounts.Denied):
        accounts.identity(tmp_path, user)
    first, second = [accounts.login(tmp_path, "operator", password) for _ in range(2)]
    accounts.logout(first)
    with pytest.raises(accounts.Denied):
        accounts.identity(tmp_path, first)
    accounts.require(tmp_path, second, "supervisor")
    accounts.disable(tmp_path, admin, "operator")
    with pytest.raises(accounts.Denied):
        accounts.identity(tmp_path, second)
    with pytest.raises(accounts.Denied):
        accounts.login(tmp_path, "operator", password)


def test_missing_registration_or_wrong_root_never_falls_back(tmp_path, admin, monkeypatch):
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(accounts.Denied):
        accounts.identity(other, admin)
    original = tmp_path / accounts.DIRECTORY
    original.rename(original.with_name("preserved"))
    monkeypatch.setattr(accounts, "_PROTECTED", set())
    assert accounts.protected(tmp_path)
    with pytest.raises(accounts.Denied):
        accounts.require(tmp_path, None, "operator")
    with pytest.raises(accounts.Denied):
        accounts.identity(tmp_path, admin)
    with pytest.raises(accounts.Denied):
        accounts.initialize(tmp_path, "alternate", secrets.token_urlsafe(24))
    assert not original.exists()
    monkeypatch.setenv(accounts.REQUIRE_LOGIN, "1")
    assert accounts.protected(other)
    with pytest.raises(accounts.Denied):
        accounts.require(other, None, "operator")


@pytest.mark.parametrize("damage", ["marker", "replacement", "sidecar", "invalid", "missing"])
def test_account_storage_failures_do_not_unlock_a_shared_station(
    tmp_path, admin, damage, monkeypatch
):
    account = create(tmp_path, admin, "operator")
    db = tmp_path / accounts.DIRECTORY / "accounts.sqlite3"
    marker = tmp_path / accounts._MARKER
    if damage == "marker":
        marker.rename(marker.with_suffix(".preserved"))
    elif damage == "sidecar":
        db.with_suffix(".sqlite3-wal").touch()
    elif damage == "invalid":
        with db.open("r+b") as output:
            output.write(bytes(20))
    else:
        saved = db.rename(db.with_suffix(".preserved"))
        if damage == "replacement":
            db.write_bytes(saved.read_bytes())
    monkeypatch.setattr(accounts, "_PROTECTED", set())
    assert accounts.protected(tmp_path)
    for claimant in (account, None):
        with pytest.raises(accounts.Denied):
            accounts.require(tmp_path, claimant, "operator")
    with pytest.raises(accounts.Denied):
        accounts.roster(tmp_path, admin)
    assert not (tmp_path / client.DIRECTORY).exists()


def test_console_rejects_plaintext_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *args: "owner")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(
        console.getpass, "getpass", Mock(side_effect=console.getpass.GetPassWarning())
    )
    with pytest.raises(accounts.Denied):
        console.sign_in(tmp_path)


def test_roles_checked_before_open_submission_and_recovery(tmp_path, admin, offline_api):
    user = create(tmp_path, admin, "operator")
    reviewer = create(tmp_path, admin, "supervisor")
    assert client.review_local(tmp_path, reviewer) == ()
    for actor in (None, admin, reviewer, accounts.Session()):
        view = finish(client.CheckRun(tmp_path, client.Progress(), ("dim",), session=actor))
        assert view.problem == "access" and view.blocked and not offline_api
        assert not (tmp_path / client.DIRECTORY).exists()
    ready = finish(client.CheckRun(tmp_path, session=user))
    done = finish(client.CheckRun(tmp_path, ready, ("dim",), session=user))
    assert done.rows[0].state == "succeeded" and submissions(offline_api) == 1
    assert client.review_local(tmp_path, reviewer) == done.rows
    assert client.review_local(tmp_path, user) is None
    assert client.verify_history(tmp_path, session=user).reason == "access"
    path, key, seals = client._journal(tmp_path, None, create=False)
    with store.open_store(path, key, checkpoint=seals) as log:
        log.save(store.Record(2, "bright"))
    original = path.read_bytes()
    for actor in (None, reviewer, admin):
        with (
            pytest.raises(service.Refused, match="forbidden"),
            service.supervise(path, key, checkpoint=seals, scope=service.Scope(), session=actor),
        ):
            pytest.fail("Unauthorized open")
    assert client.review_local(tmp_path, reviewer)[1].state == "reserved"
    assert path.read_bytes() == original and submissions(offline_api) == 1


def test_revocation_is_enforced_by_a_live_supervisor(tmp_path, admin, offline_api):
    user = create(tmp_path, admin, "operator")
    path, key, seals = client._journal(tmp_path, None, create=True)
    with service.supervise(
        path, key, checkpoint=seals, scope=service.Scope(1, ("dim",)), session=user
    ) as owner:
        assert owner.records() == ()
        accounts.disable(tmp_path, admin, "operator")
        for method, args in [
            (owner.records, ()),
            (owner.status, (1,)),
            (owner.submit, (1, "dim")),
            (owner.cancel, (1,)),
        ]:
            with pytest.raises(service.Refused, match="forbidden"):
                method(*args)
    assert not offline_api


def test_logout_at_worker_boundary_prevents_dispatch(tmp_path, admin, offline_api, monkeypatch):
    user = create(tmp_path, admin, "operator")
    called = []

    def measure(condition, cancel, charge, frame, *, deadline):
        accounts.logout(user)
        called.append(charge())
        return service.probe_worker.Outcome("cancelled")

    monkeypatch.setattr(service.probe_worker, "run", measure)
    ready = finish(client.CheckRun(tmp_path, session=user))
    finish(client.CheckRun(tmp_path, ready, ("dim",), session=user))
    assert called == [False]
    path, key, seals = client._journal(tmp_path, None, create=False)
    with store.open_store(path, key, checkpoint=seals) as log:
        assert log.records[1].charged == 0


def test_audit_cli_accepts_only_the_designated_role(tmp_path, monkeypatch, capsys):
    root, profile, ext = [tmp_path / p for p in ("root", "profile", "ext")]
    for d in root, profile, ext:
        d.mkdir()
    monkeypatch.chdir(root)
    monkeypatch.setenv("USERPROFILE", str(profile))
    monkeypatch.setenv("LOCALAPPDATA", str(profile))
    monkeypatch.setenv(audit.ENVIRONMENT, str(ext))
    password = secrets.token_urlsafe(24)
    accounts.initialize(root, "owner", password)
    admin = accounts.login(root, "owner", password)
    accounts.provision(root, admin, "audit", "supervisor", password)

    def call(action, user):
        monkeypatch.setattr(console, "sign_in", lambda root: accounts.login(root, user, password))
        monkeypatch.setattr(sys, "argv", ["probe_audit", action])
        code = cli.main()
        captured = capsys.readouterr()
        assert password not in captured.out and str(root) not in captured.out
        return code, json.loads(captured.out)

    assert call("prepare", "audit")[1]["error"] == "access_denied"
    assert not list(ext.iterdir())
    assert call("prepare", "owner")[0] == 0
    assert call("inspect", "owner")[0] == 2
    assert call("inspect", "audit")[0] == 0
    client._journal(root, None, create=True, audit_dir=ext)
    assert call("verify", "audit")[0] == 0
    assert call("compare", "owner")[1]["error"] == "access_denied"


def test_console_setup_and_password_change(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["probe_accounts", "init"])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert console.main() == 2 and not accounts.protected(tmp_path)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda *a: "local-admin")
    original, new = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    monkeypatch.setattr(
        console.getpass, "getpass", Mock(side_effect=[original, original, original, new, new])
    )
    assert console.main() == 0
    active = accounts.login(tmp_path, "local-admin", original)
    monkeypatch.setattr(sys, "argv", ["probe_accounts", "password"])
    assert console.main() == 0
    with pytest.raises(accounts.Denied):
        accounts.identity(tmp_path, active)
    with pytest.raises(accounts.Denied):
        accounts.login(tmp_path, "local-admin", original)
    assert accounts.login(tmp_path, "local-admin", new)
    captured = capsys.readouterr()
    assert all(value not in captured.out + captured.err for value in (original, new, str(tmp_path)))
