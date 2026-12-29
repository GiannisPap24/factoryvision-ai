"""Synthetic-only Windows disaster-recovery rehearsals, using separate private trees."""

import hashlib
import json
import os
import secrets
import sys
from pathlib import Path

import pytest
from test_probe_activity import _db, _snapshot, run
from test_probe_activity import station as station
from test_probe_client import offline_api as offline_api
from test_probe_client import submissions

from factoryvision import probe_backup as console
from factoryvision.inference import probe_accounts as ac
from factoryvision.inference import probe_archive as arc
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_backup as backup
from factoryvision.inference import probe_backup_cipher as cipher
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows CNG and DPAPI")


class _Fixture(tuple):
    def __repr__(self):
        return "<temporary synthetic station>"


@pytest.fixture
def ready(station, tmp_path, monkeypatch):
    for sub in ("vault", "archives", "other", "profile2", "log", "log2", "ref"):
        (tmp_path / sub).mkdir()
    monkeypatch.setenv("USERPROFILE", os.environ["LOCALAPPDATA"])
    monkeypatch.setenv(arc.ENVIRONMENT, str(tmp_path / "archives"))
    return _Fixture((*station, tmp_path / "vault" / "copy.fvbk", secrets.token_bytes(32)))


def reserve(tmp, monkeypatch, audited=False):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp / "profile2"))
    monkeypatch.setenv("USERPROFILE", str(tmp / "profile2"))
    monkeypatch.setenv(arc.ENVIRONMENT, str(tmp / "other"))
    if audited:
        monkeypatch.setenv(audit.ENVIRONMENT, str(tmp / "log2"))
    return tmp / "replacement"


def rotate(root, owner):
    plan = client.archive_activity(root, owner)
    assert plan and plan.rows and client.archive_activity(root, owner, confirm=plan) == plan


def replace_access(root, owner, role, alias):
    pw = secrets.token_urlsafe(27)
    ac.provision(root, owner, alias, role, pw, replace=True)
    return ac.login(root, alias, pw)


@pytest.mark.parametrize("audited", [False, True])
def test_restore_preserves_chain_and_reissues_access(
    ready, offline_api, monkeypatch, tmp_path, audited
):
    root, admin, operator, review, path, key = ready
    log = ref = None
    if audited:
        log = tmp_path / "log"
        ref = tmp_path / "ref"
        audit.prepare(log, root)
        monkeypatch.setenv(audit.ENVIRONMENT, str(log))
    assert run(root, operator, external=log).rows[0].state == "succeeded"
    if audited:
        assert client.verify_history(root, session=review).status == "consistent"
        (ref / audit.FILENAME).write_bytes((log / audit.FILENAME).read_bytes())
    else:
        assert len(client.review_local(root, review)) == 1
    rotate(root, admin)
    original = run(root, operator, "bright", external=log)
    assert len(original.rows) == 2
    rotate(root, admin)
    if audited:
        assert client.verify_history(root, session=review).status == "consistent"
    else:
        assert len(client.review_local(root, review)) == 2
    history = client.activity_history(root, review)
    ac.disable(root, admin, "shift-one")
    previous = _snapshot(root, tmp_path / "log", tmp_path / "archives", tmp_path / "ref")
    summary = backup.create(root, admin, path, key)
    assert (summary.requests, summary.actions, summary.archives, summary.accounts) == (2, 8, 2, 3)
    assert summary.audited == audited
    raw = path.read_bytes()
    assert summary.fingerprint == hashlib.sha256(raw).hexdigest()
    assert b"shift-owner" not in raw and b"bright" not in raw
    payload = cipher.unseal(key, raw)
    assert str(root).encode() not in payload and b"SQLite format" not in payload
    with ac._database(root) as db:
        for salt, secret in db.execute("SELECT salt,verifier FROM accounts"):
            for value in (salt, secret):
                assert value not in payload and value.hex().encode() not in payload
    assert backup.verify(path, key, summary.fingerprint, reference=ref) == summary
    assert ac.recovery_info(root, admin) is None
    target = reserve(tmp_path, monkeypatch, audited)
    pw = secrets.token_urlsafe(27)
    assert (
        backup.restore(target, path, key, summary.fingerprint, pw, retired=True, reference=ref)
        == summary
    )
    assert submissions(offline_api) == 2
    assert _snapshot(root, tmp_path / "log", tmp_path / "archives", tmp_path / "ref") == previous
    assert path.read_bytes() == raw
    assert (target / client.DIRECTORY / "owner.id").read_bytes() != (
        root / client.DIRECTORY / "owner.id"
    ).read_bytes()
    assert (
        arc.target(tmp_path / "other", 1).read_bytes()
        != arc.target(tmp_path / "archives", 1).read_bytes()
    )
    assert client.activity_history(target, review) is None
    new = ac.login(target, "shift-owner", pw)
    assert ac.recovery_info(target, new)[::2] == (summary.fingerprint, 2)
    assert [row[2] for row in ac.roster(target, new) if row[1] != "administrator"] == [0, 0]
    with pytest.raises(ac.Denied):
        ac.login(target, "shift-review", pw)
    rev = replace_access(target, new, "supervisor", "shift-review")
    assert client.activity_history(target, rev) == history
    if audited:
        assert client.verify_history(target, session=rev).status == "consistent"
        assert (tmp_path / "log2" / audit.FILENAME).read_bytes() != (
            log / audit.FILENAME
        ).read_bytes()
        with monkeypatch.context() as patch:
            patch.setenv(audit.REFERENCE_ENVIRONMENT, str(ref))
            assert client.verify_history(target, session=rev, compare=True).status != "consistent"
    else:
        assert client.review_local(target, rev) == original.rows
    op = replace_access(target, new, "operator", "shift-one")
    after = run(target, op, "dim", external=tmp_path / "log2" if audited else None)
    assert after.rows[:2] == original.rows and after.rows[2].slot == 3
    assert submissions(offline_api) == 3
    rotate(target, new)
    next_copy = path.with_name("next.fvbk")
    assert backup.create(target, new, next_copy, secrets.token_bytes(32)).requests == 3


@pytest.mark.parametrize("variant", ["empty", "reviews", "archived", "unattributed"])
def test_partial_history_and_earlier_slots(ready, monkeypatch, tmp_path, variant):
    root, owner, _, review, path, key = ready
    if variant == "unattributed":
        journal = client._journal(root, None, create=True)
        with store.open_store(journal[0], journal[1], checkpoint=journal[2]) as db:
            db.save(store.Record(1, "dim"))
            db.save(store.Record(1, "dim", "cancelled"))
    elif variant != "empty":
        assert client.review_local(root, review) == ()
        if variant == "archived":
            rotate(root, owner)
    h = client.activity_history(root, review)
    before = _db(root).read_bytes()
    s = backup.create(root, owner, path, key)
    assert _db(root).read_bytes() == before
    target = reserve(tmp_path, monkeypatch)
    pw = secrets.token_urlsafe(26)
    backup.restore(target, path, key, s.fingerprint, pw, retired=True)
    adm = ac.login(target, "shift-owner", pw)
    rev = replace_access(target, adm, "supervisor", "shift-review")
    assert client.activity_history(target, rev) == h
    assert len(client.review_local(target, rev)) == int(variant == "unattributed")


@pytest.mark.parametrize("actor", ["operator", "supervisor", "none", "revoked"])
def test_only_current_administrator_creates(ready, actor):
    root, admin, op, rev, path, key = ready
    ac.logout(admin)
    with pytest.raises((ac.Denied, cipher.InvalidBackup)):
        backup.create(
            root,
            {"operator": op, "supervisor": rev, "none": None, "revoked": admin}[actor],
            path,
            key,
        )
    assert not path.exists()


@pytest.mark.parametrize(
    "damage",
    ["key", "tag", "body", "nonce", "truncated", "receipt", "duplicate", "oversize", "magic"],
)
def test_cipher_and_independent_receipt_before_writes(ready, monkeypatch, tmp_path, damage):
    root, admin, _, _, path, key = ready
    s = backup.create(root, admin, path, key)
    raw = bytearray(path.read_bytes())
    expected = s.fingerprint
    if damage == "key":
        key = secrets.token_bytes(32)
    elif damage == "receipt":
        expected = "a" * 64
    elif damage == "duplicate":
        os.link(path, path.with_name("link.fvbk"))
    elif damage == "oversize":
        monkeypatch.setattr(cipher, "MAX_FILE", len(raw) - 1)
    else:
        if damage == "truncated":
            raw = raw[:12]
        else:
            pos = {"body": -1, "nonce": 8, "tag": 21, "magic": 0}[damage]
            raw[pos] ^= 1
        path.write_bytes(raw)
        expected = hashlib.sha256(raw).hexdigest()
    target = reserve(tmp_path, monkeypatch)
    before = _snapshot(tmp_path)
    with pytest.raises(cipher.InvalidBackup):
        backup.restore(target, path, key, expected, secrets.token_urlsafe(27), retired=True)
    assert not target.exists() and before == _snapshot(tmp_path)


@pytest.mark.parametrize(
    "problem",
    [
        "busy",
        "reference",
        "existing",
        "workspace",
        "profile",
        "archive",
        "relative",
        "wrong-suffix",
        "symlink-parent",
    ],
)
def test_destination_and_maintenance_boundaries(ready, monkeypatch, tmp_path, problem):
    root, admin, _, _, path, key = ready
    if problem == "busy":
        monkeypatch.setattr(client, "_CAPACITY", type(client._CAPACITY)(0))
    elif problem == "reference":
        monkeypatch.setenv(audit.REFERENCE_ENVIRONMENT, str(tmp_path / "ref"))
    elif problem == "existing":
        path.write_bytes(b"keep")
    elif problem == "workspace":
        path = root / path.name
    elif problem == "profile":
        path = Path(os.environ["USERPROFILE"]) / path.name
    elif problem == "archive":
        path = tmp_path / "archives" / path.name
    elif problem == "relative":
        path = Path(path.name)
    elif problem == "wrong-suffix":
        path = path.with_suffix(".json")
    else:
        # Simulate the shared local-path guard rejecting a redirected ancestor.
        def refuse(_):
            raise ValueError

        monkeypatch.setattr(backup, "checked_local_path", refuse)
    before = _snapshot(tmp_path)
    with pytest.raises((cipher.InvalidBackup, ValueError)):
        backup.create(root, admin, path, key)
    assert before == _snapshot(tmp_path)


@pytest.mark.parametrize(
    "problem",
    ["missing-archive", "sidecar", "unfinished", "unknown", "guard", "activity", "revoked"],
)
def test_failed_capture_never_publishes(ready, problem, monkeypatch, tmp_path):
    root, admin, _, rev, path, key = ready
    if problem == "missing-archive":
        client.review_local(root, rev)
        rotate(root, admin)
        arc.target(tmp_path / "archives", 1).rename(tmp_path / "preserved")
    elif problem == "activity":
        client.review_local(root, rev)
        with ac._database(root, write=True) as db:
            db.execute("UPDATE activity_head SET head=zeroblob(32)")
    elif problem == "revoked":
        seal = cipher.seal

        def withdraw(*a):
            value = seal(*a)
            ac.logout(admin)
            return value

        monkeypatch.setattr(cipher, "seal", withdraw)
    else:
        db, owner, seals = client._journal(root, None, create=True)
        with store.open_store(db, owner, checkpoint=seals) as book:
            book.save(store.Record(1, "dim"))
            if problem == "unknown":
                book.save(store.Record(1, "dim", "unknown"))
        if problem == "sidecar":
            db.with_name(db.name + "-wal").write_bytes(b"keep")
        if problem == "guard":
            db.with_name(db.name + "-guard").write_bytes(bytes(32))
    original = _snapshot(tmp_path)
    with pytest.raises((ac.Denied, cipher.InvalidBackup, store.Unavailable, OSError)):
        backup.create(root, admin, path, key)
    assert not path.exists() and original == _snapshot(tmp_path)


@pytest.mark.parametrize(
    "fault",
    [
        "existing",
        "retirement",
        "media",
        "audit-required",
        "profile",
        "populated",
        "inside-reference",
        "old-reference",
        "password",
    ],
)
def test_restore_refused_before_any_destination_write(ready, tmp_path, monkeypatch, fault):
    root, admin, op, _, path, key = ready
    folder = tmp_path / "log"
    monkeypatch.setenv(audit.ENVIRONMENT, str(folder))
    audit.prepare(folder, root)
    run(root, op, external=folder)
    s = backup.create(root, admin, path, key)
    reference = tmp_path / "ref"
    if fault == "old-reference":
        # A newer separately retained copy shows a missing request.
        run(root, op, "bright", external=folder)
    (reference / audit.FILENAME).write_bytes((folder / audit.FILENAME).read_bytes())
    target = reserve(tmp_path, monkeypatch, True)
    pw = secrets.token_urlsafe(27)
    if fault == "existing":
        target.mkdir()
    elif fault == "media":
        original = backup._checked_folder

        def volatile(parent):
            if parent == target.parent:
                with monkeypatch.context() as patch:
                    patch.setattr(backup.ctypes.windll.kernel32, "GetDriveTypeW", lambda _: 6)
                    return original(parent)
            return original(parent)

        monkeypatch.setattr(backup, "_checked_folder", volatile)
    elif fault == "audit-required":
        monkeypatch.delenv(audit.ENVIRONMENT)
    elif fault == "populated":
        (tmp_path / "other" / "keep").write_bytes(b"preserve")
    elif fault == "inside-reference":
        target = reference / "new"
    elif fault == "profile":
        store.profile_seal(target / client.DIRECTORY / "checks.sqlite3").parent.mkdir(parents=True)
    elif fault == "password":
        pw = "short"
    before = _snapshot(tmp_path)
    with pytest.raises((ac.Denied, cipher.InvalidBackup)):
        backup.restore(
            target, path, key, s.fingerprint, pw, retired=fault != "retirement", reference=reference
        )
    assert _snapshot(tmp_path) == before and target.exists() == (fault == "existing")


@pytest.mark.parametrize("step", ["archive", "readback", "rename"])
def test_partial_replacement_never_allows_access(ready, monkeypatch, tmp_path, step):
    root, admin, op, _, path, key = ready
    run(root, op)
    rotate(root, admin)
    s = backup.create(root, admin, path, key)
    target = reserve(tmp_path, monkeypatch)
    saved = _snapshot(root, path.parent)
    pw = secrets.token_urlsafe(28)

    def fail(*args):
        raise OSError

    with monkeypatch.context() as patch:
        where, name = {
            "archive": (arc, "write"),
            "readback": (backup, "_readback"),
            "rename": (Path, "rename"),
        }[step]
        patch.setattr(where, name, fail)
        # Storage errors inside the protected account transaction are redacted.
        with pytest.raises(ac.Denied if step == "archive" else OSError):
            backup.restore(target, path, key, s.fingerprint, pw, retired=True)
    assert saved == _snapshot(root, path.parent)
    assert ac.protected(target) and not (target / ac._MARKER).exists()
    assert (target / ac._MARKER.with_suffix(".pending")).exists()
    with pytest.raises(ac.Denied):
        ac.login(target, "shift-owner", pw)
    with pytest.raises(cipher.InvalidBackup):
        backup.restore(target, path, key, s.fingerprint, pw, retired=True)


def test_lone_pending_receipt_prevents_adoption(tmp_path, monkeypatch):
    folder = tmp_path / "new"
    file = folder / ac._MARKER.with_suffix(".pending")
    file.parent.mkdir(parents=True)
    file.write_bytes(b"pending")
    monkeypatch.delenv(ac.REQUIRE_LOGIN, raising=False)
    assert ac.protected(folder)
    with pytest.raises(ac.Denied):
        ac.initialize(folder, "admin", secrets.token_urlsafe(25))
    assert not _db(folder).exists()


@pytest.mark.parametrize("field", ["users", "timeline", "clock", "schema", "history"])
def test_correct_key_cannot_load_invalid_content(ready, tmp_path, field):
    root, owner, op, review, path, key = ready
    run(root, op)
    client.review_local(root, review)
    rotate(root, owner)
    data = json.loads(backup._capture(root, owner))
    if field == "users":
        data[1].append(data[1][0])
    elif field == "timeline":
        data[4][-1][-1][1] += 1
    elif field == "clock":
        data[0] = False
    elif field == "history":
        data[4][2][0][0] = 2001
    else:
        data[3][1][0] = "unknown"
    blob = cipher.seal(key, backup._dump(data))
    path.write_bytes(blob)
    with pytest.raises(cipher.InvalidBackup):
        backup.verify(path, key, hashlib.sha256(blob).hexdigest())


def test_unconfirmed_write_never_overwrites_or_changes_source(ready, monkeypatch):
    root, owner, _, _, path, key = ready
    before = _snapshot(root)

    def fail(_):
        raise OSError

    with monkeypatch.context() as patch:
        patch.setattr(backup.os, "fsync", fail)
        with pytest.raises(OSError):
            backup.create(root, owner, path, key)
    original = path.read_bytes()
    with pytest.raises(cipher.InvalidBackup):
        backup.create(root, owner, path, key)
    assert _snapshot(root) == before and path.read_bytes() == original


def test_console_requires_private_interactive_streams(monkeypatch, ready, capsys):
    *_, path, _key = ready
    monkeypatch.setattr(sys, "argv", ["backup", "create", "--file", str(path)])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert console.main() == 2 and not path.exists()
    output = capsys.readouterr()
    assert not output.out and str(path) not in output.err and "not confirmed" in output.err


def test_console_rehearsal(ready, tmp_path, monkeypatch, capsys):
    root, admin, _, _, path, key = ready
    monkeypatch.chdir(root)
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: True)
    monkeypatch.setattr(console.console, "sign_in", lambda r: admin)
    real = secrets.token_bytes
    monkeypatch.setattr(
        console.secrets, "token_bytes", lambda size: key if size == 32 else real(size)
    )
    monkeypatch.setattr("builtins.input", lambda _: "CREATE")
    monkeypatch.setattr(console.console, "_secret", lambda _: key.hex())
    monkeypatch.setattr(sys, "argv", ["backup", "create", "--file", str(path)])
    assert console.main() == 0
    output = capsys.readouterr()
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    assert output.out.count(key.hex()) == 1 and expected in output.out
    monkeypatch.setattr(console.secrets, "token_bytes", real)
    monkeypatch.setattr("builtins.input", lambda _: expected)
    monkeypatch.setattr(sys, "argv", ["backup", "verify", "--file", str(path)])
    assert console.main() == 0
    target = reserve(tmp_path, monkeypatch)
    monkeypatch.setattr(
        sys, "argv", ["backup", "restore", "--file", str(path), "--station", str(target)]
    )
    assert console.main() == 2 and not target.exists()
    secret = secrets.token_urlsafe(28)
    inputs = iter([expected, "RESTORE " + expected[:12]])
    hidden = iter([key.hex(), secret, secret])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    monkeypatch.setattr(console.console, "_secret", lambda _: next(hidden))
    assert console.main() == 0
    output = capsys.readouterr()
    for item in (key.hex(), str(path), secret, "shift-owner"):
        assert item not in output.out + output.err
    assert ac.login(target, "shift-owner", secret)
