"""Isolated Windows inspection accounts, fabricated observations and no model execution."""

import os
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from test_follow_up import OPEN, change
from test_reporting import snapshot
from test_visual_store import add, sample, visual
from test_visual_store import clock as clock

from factoryvision import inspection_accounts as cli
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import probe_accounts, reporting, review
from factoryvision.inference import visual_store as store
from factoryvision.inference.batch import BatchService
from factoryvision.inference.capture_series import Series
from factoryvision.inference.metalparts import MetalPartsService
from factoryvision.inference.metalparts_feature import MetalPartsFeatureService
from factoryvision.inference.service import InspectionService


@pytest.fixture
def station(tmp_path):
    if os.name != "nt":
        pytest.skip("Current Windows profile storage")
    password = secrets.token_urlsafe(27)
    access.initialize(tmp_path, "shift-admin", password)
    admin = access.login(tmp_path, "shift-admin", password)
    handles = {"administrator": admin}
    for role in access.ROLES:
        access.provision(tmp_path, admin, "shift-" + role, role, password)
        handles[role] = access.login(tmp_path, "shift-" + role, password)
    return handles, password


def test_empty_owner_mode_and_mandatory_sign_in(tmp_path, monkeypatch):
    assert not access.protected(tmp_path)
    assert not store.inventory(tmp_path).entries
    assert access.download(b"owner") == b"owner"
    monkeypatch.setenv(vault.REQUIRE_LOGIN, "")
    with pytest.raises(access.Denied):
        history.browse(tmp_path)
    with pytest.raises(access.Denied):
        access.login(tmp_path, "missing", secrets.token_urlsafe())
    assert not list(tmp_path.iterdir())


def test_no_adoption_or_fallback(tmp_path):
    path = tmp_path / history.FILE
    path.parent.mkdir()
    path.write_bytes(b"existing")
    with pytest.raises(access.Denied):
        access.initialize(tmp_path, "admin", secrets.token_urlsafe())
    assert path.read_bytes() == b"existing"
    assert not (tmp_path / vault.FILE).exists()
    (tmp_path / vault.MARKER).touch()
    with pytest.raises(access.Denied):
        store.inventory(tmp_path)
    assert not (tmp_path / store.FILE).exists()


def test_enrollment_and_concealed_data(tmp_path, station, clock, monkeypatch):
    users, password = station
    monkeypatch.setattr(vault, "_CHUNK", 16384)
    admin = users["administrator"]
    with pytest.raises(access.Denied):
        access.initialize(tmp_path, "admin", password)
    run = history.from_batch(snapshot())
    with access.bind(tmp_path, users["operator"]):
        history.append(tmp_path, run)
        value = visual()
        case = store.save(tmp_path, value, permitted=True)
        current = store.inventory(tmp_path)
        assert store.load(tmp_path, current.token, case) == value
    raw = (tmp_path / vault.FILE).read_bytes()
    for private in [
        password,
        run.run_id,
        case,
        "shift-admin",
        "shift-operator",
        "fv_follow_up",
        "fv_visual",
        "fv_inspections",
        "history.record",
    ]:
        assert private.encode() not in raw
    assert value.crop[:2048] not in raw
    assert not (tmp_path / history.FILE).exists() and not (tmp_path / store.FILE).exists()
    with access.bind(tmp_path, admin), pytest.raises(access.Denied):
        history.browse(tmp_path)
    with access.bind(tmp_path, users["supervisor"]):
        assert change(tmp_path, case, OPEN).current == OPEN
        token = store.inventory(tmp_path).token
        store.pin(tmp_path, token, case, confirmed=True)
        clock(30)
        with pytest.raises(store.StorageError, match="changed"):
            store.remove(tmp_path, token, case, confirmed=True)
        now = store.inventory(tmp_path)
        assert now.entries[0].pinned and not now.entries[0].has_crop
        assert history.export_selection(tmp_path, history.browse(tmp_path)) == (run,)
        history.remove(tmp_path, snapshot=history.browse(tmp_path).snapshot, run_id=run.run_id)
        store.remove(tmp_path, now.token, case, confirmed=True)
        assert not store.inventory(tmp_path).entries and not history.browse(tmp_path).runs
    events = access.activity(tmp_path, admin)
    assert ("shift-operator", "history.record", "ok") in [r[1:4] for r in events]
    assert ("shift-supervisor", "visual.assign", "ok") in [r[1:4] for r in events]
    assert case not in str(events) and run.run_id not in str(events)


def test_separation_and_backend_denials(tmp_path, station, clock):
    users, password = station
    admin = users["administrator"]
    run = history.from_batch(snapshot())
    entry = visual()
    record, _ = sample()
    report = reporting.create_report(snapshot())
    with access.bind(tmp_path, users["operator"]):
        history.append(tmp_path, run)
        case = store.save(tmp_path, entry, permitted=True)
    for role in ("reader", "operator"):
        with access.bind(tmp_path, users[role]):
            page = history.browse(tmp_path)
            assert history.view_selection(tmp_path, page) == (run,)
            token = store.inventory(tmp_path).token
            assert store.load_grids(tmp_path, token, [case]) == {case: entry.grid}
            assert store.load(tmp_path, token, case) == entry
            for forbidden in (
                lambda page=page: history.remove(tmp_path, snapshot=page.snapshot, run_id=None),
                lambda page=page: history.export_selection(tmp_path, page),
                lambda token=token: store.remove(tmp_path, token, None, confirmed=True),
                lambda token=token: store.follow_up(tmp_path, token, case, OPEN, confirmed=True),
                lambda token=token: store.pin(tmp_path, token, case, confirmed=True),
                lambda: Series(1, 1, ((1, None),)).json_bytes("Upload"),
                lambda: reporting.csv_bytes(report),
                lambda: reporting.json_bytes(report),
                lambda: review.csv_bytes((record,)),
                lambda: review.json_bytes((record,)),
                lambda role=role: access.activity(tmp_path, users[role]),
                lambda role=role: access.roster(tmp_path, users[role]),
                lambda role=role: access.provision(
                    tmp_path, users[role], "new-id", "supervisor", password
                ),
            ):
                with pytest.raises(access.Denied):
                    forbidden()
            assert access.download(b"private")() == b""
    with access.bind(tmp_path, users["reader"]):
        with pytest.raises(access.Denied):
            history.append(tmp_path, run)
        with pytest.raises(access.Denied):
            store.save(tmp_path, entry, permitted=True)
        with pytest.raises(access.Denied):
            review.revise(record, record.decision, "", review.utc_now())
        service = InspectionService(tmp_path)
        for blocked in (
            lambda: service.inspect(b"", "autoencoder"),
            lambda: MetalPartsService(tmp_path).inspect(b""),
            lambda: MetalPartsFeatureService(tmp_path).inspect(b""),
            lambda: BatchService(service, None, None).run(snapshot()),
        ):
            with pytest.raises(access.Denied):
                blocked()
    events = access.activity(tmp_path, admin)
    assert ("shift-operator", "history.delete", "denied") in [r[1:4] for r in events]
    assert ("shift-reader", "visual.review", "denied") in [r[1:4] for r in events]
    assert len([r for r in events if r[2] == "run" and r[3] == "denied"]) == 4
    with pytest.raises(access.Denied):
        history.browse(tmp_path)
    with pytest.raises(access.Denied):
        access.require(tmp_path, "run")
    with pytest.raises(access.Denied):
        access.identity(tmp_path, access.Session())
    probe_accounts.initialize(tmp_path, "shift-admin", password)
    with pytest.raises(access.Denied):
        access.identity(tmp_path, probe_accounts.login(tmp_path, "shift-admin", password))
    with pytest.raises(probe_accounts.Denied):
        probe_accounts.identity(tmp_path, admin)


def test_deferred_access_and_revocation(tmp_path, station, monkeypatch):
    users, password = station
    admin = users["administrator"]
    token = users["supervisor"]
    with access.bind(tmp_path, token), ThreadPoolExecutor(max_workers=1) as pool:
        deliver = access.download(b"private")
        assert pool.submit(deliver).result() == b"private"
        with pytest.raises(access.Denied):
            pool.submit(store.inventory, tmp_path).result()
        access.disable(tmp_path, admin, "shift-supervisor")
        with pytest.raises(access.Denied):
            history.browse(tmp_path)
        assert pool.submit(deliver).result() == b""
    with pytest.raises(access.Denied):
        access.login(tmp_path, "shift-supervisor", password)
    access.provision(tmp_path, admin, "shift-supervisor", "reader", password, replace=True)
    assert deliver() == b""
    with pytest.raises(access.Denied):
        access.identity(tmp_path, token)
    with pytest.raises(access.Denied):
        access.disable(tmp_path, admin, "shift-admin")
    with pytest.raises(access.Denied):
        access.provision(tmp_path, admin, "shift-admin", "operator", password, replace=True)
    with pytest.raises(access.Denied):
        access.provision(tmp_path, admin, "another", "administrator", password)
    with pytest.raises(access.Denied):
        access.provision(tmp_path, admin, "shift-reader", "operator", password)
    access.change_password(tmp_path, users["operator"], secrets.token_urlsafe())
    with pytest.raises(access.Denied):
        access.identity(tmp_path, users["operator"])
    access.logout(users["reader"])
    with pytest.raises(access.Denied):
        access.identity(tmp_path, users["reader"])
    deadline = access.time.monotonic() + access.LIFETIME
    monkeypatch.setattr(access.time, "monotonic", lambda: deadline)
    with pytest.raises(access.Denied):
        access.roster(tmp_path, admin)


def test_throttle_persistence_and_bounded_log(tmp_path, station, monkeypatch):
    users, password = station
    monkeypatch.setattr(access, "MAX_EVENTS", 3)
    now = int(access.time.time())
    monkeypatch.setattr(access.time, "time", lambda: now)
    for alias in ["unknown"] + ["shift-reader"] * 5:
        with pytest.raises(access.Denied):
            access.login(tmp_path, alias, secrets.token_urlsafe())
    with pytest.raises(access.Denied):
        access.login(tmp_path, "shift-reader", password)
    now += 60
    assert access.login(tmp_path, "shift-reader", password)
    events = access.activity(tmp_path, users["administrator"])
    assert len(events) == 3 and events[1][1:4] == ("-", "login", "denied")


def test_same_station_restore_and_corruption(tmp_path, station):
    users, password = station
    run = history.from_batch(snapshot())
    with access.bind(tmp_path, users["operator"]):
        history.append(tmp_path, run)
        key = add(tmp_path)
    other = tmp_path / "other"
    for handle in users.values():
        access.logout(handle)
    db = tmp_path / vault.FILE
    marker = tmp_path / vault.MARKER
    backup = db.read_bytes()
    (other / vault.DIRECTORY).mkdir(parents=True)
    (other / vault.FILE).write_bytes(backup)
    (other / vault.MARKER).write_bytes(marker.read_bytes())
    with pytest.raises(access.Denied):
        access.login(other, "shift-reader", password)
    db.unlink()
    with pytest.raises(access.Denied):
        history.browse(tmp_path)
    with pytest.raises(access.Denied):
        access.login(tmp_path, "shift-reader", password)
    db.write_bytes(backup)
    reader = access.login(tmp_path, "shift-reader", password)
    with access.bind(tmp_path, reader):
        assert history.browse(tmp_path).runs == (run,)
        assert store.inventory(tmp_path).entries[0].key == key
        with pytest.raises(access.Denied):
            history.export_selection(tmp_path, history.browse(tmp_path))
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("DELETE FROM sealed WHERE kind='history'")
        with pytest.raises(access.Denied):
            history.browse(tmp_path)
        assert not (tmp_path / history.FILE).exists()
    marker.write_bytes(secrets.token_bytes(32))
    with pytest.raises(access.Denied):
        access.identity(tmp_path, reader)


def test_console_only_and_no_password_arguments(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.sys, "argv", ["inspection_accounts", "init"])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    assert cli.main() == 2
    with pytest.raises(access.Denied):
        cli._secret("")
    if os.name != "nt":
        return
    password = secrets.token_urlsafe(24)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda *a: "station-owner")
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: password)
    assert cli.main() == 0
    monkeypatch.setattr(cli.sys, "argv", ["inspection_accounts", "password"])
    assert cli.main() == 0
    output = capsys.readouterr()
    assert password not in output.out + output.err


def test_failed_password_setup_never_enrolls(tmp_path, monkeypatch):
    def unavailable(*args):
        raise probe_accounts.Denied()

    monkeypatch.setattr(probe_accounts, "_derive", unavailable)
    with pytest.raises(access.Denied):
        access.initialize(tmp_path, "owner", secrets.token_urlsafe())
    assert not list(tmp_path.iterdir())
