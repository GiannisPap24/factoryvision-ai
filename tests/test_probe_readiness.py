"""Private synthetic copies only. Never activate a replacement or dispatch during rehearsal."""

import os
import sys

import pytest
from test_probe_activity import _snapshot, run
from test_probe_activity import station as station
from test_probe_backup import ready as ready
from test_probe_backup import rotate
from test_probe_client import offline_api as offline_api
from test_probe_client import submissions

from factoryvision import probe_backup as console
from factoryvision.inference import probe_accounts as ac
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_backup as backup
from factoryvision.inference import probe_readiness as health
from factoryvision.inference.probe_backup_cipher import InvalidBackup

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows diagnostics recovery")


@pytest.fixture
def point(ready, monkeypatch, tmp_path):
    root, admin, operator, review, path, key = ready
    log = tmp_path / "log"
    ref = tmp_path / "ref"
    audit.prepare(log, root)
    monkeypatch.setenv(audit.ENVIRONMENT, str(log))
    run(root, operator, external=log)
    rotate(root, admin)
    (ref / audit.FILENAME).write_bytes((log / audit.FILENAME).read_bytes())
    summary = backup.create(root, admin, path, key)
    return (root, admin, path, key, summary.fingerprint), ref, tmp_path / "other"


def test_whole_rehearsal_readback_inactive_and_latest_status(ready, point, offline_api, tmp_path):
    args, ref, scratch = point
    root, admin, path, key, expected = args
    assert health.health(root, admin).status == "unrecorded"
    baseline = _snapshot(root, tmp_path / "log", tmp_path / "archives", ref, path.parent)
    record = health.check(*args, reference=ref)
    assert record.drilled is None and record.events > 0
    before = dict(os.environ)
    assert health.health(root, admin).status == "matching"
    record = health.check(*args, reference=ref, scratch=scratch)
    assert record.drilled == record.checked and record.fingerprint == expected
    assert health.health(root, admin).point == record
    assert not list(scratch.iterdir()) and before == dict(os.environ)
    again = health.check(*args, reference=ref)
    assert again.drilled == record.drilled
    assert submissions(offline_api) == 1 and ac.recovery_info(root, admin) is None
    current = _snapshot(root, tmp_path / "log", tmp_path / "archives", ref, path.parent)
    _, sealed = current.pop(root / health._FILE)
    assert current == baseline and key not in sealed and expected.encode() not in sealed
    assert b"shift-owner" not in sealed and b"bright" not in sealed
    run(root, ready[2], "bright", external=tmp_path / "log")
    assert health.health(root, admin).status == "changed"
    with pytest.raises(InvalidBackup):
        health.check(*args, reference=ref, scratch=scratch)
    assert health.health(root, admin).point == again
    later = path.with_name("new.fvbk")
    newer = backup.create(root, admin, later, key)
    with pytest.raises(InvalidBackup):
        health.check(root, admin, later, key, newer.fingerprint, reference=ref)
    (ref / audit.FILENAME).write_bytes((tmp_path / "log" / audit.FILENAME).read_bytes())
    assert health.check(root, admin, later, key, newer.fingerprint, reference=ref).drilled is None


def test_readback_failure_does_not_publish_or_damage_previous(point, monkeypatch):
    args, ref, scratch = point
    root, admin, *_ = args
    good = health.check(*args, reference=ref)
    before = dict(os.environ)
    seen = []

    def interrupt(target, *a):
        assert not (target / ac._MARKER).exists()
        assert (target / ac._MARKER).with_suffix(".pending").is_file()
        seen.append(True)
        raise InvalidBackup()

    monkeypatch.setattr(backup, "_readback", interrupt)
    with pytest.raises(InvalidBackup):
        health.check(*args, reference=ref, scratch=scratch)
    assert seen == [True] and not list(scratch.iterdir()) and before == dict(os.environ)
    assert health.health(root, admin).point == good


def test_unreadable_or_wrong_location_never_counts_as_verified(point, monkeypatch):
    args, ref, scratch = point
    root, admin, path, *_ = args
    for folder in (path.parent, root, ref, root.parent, ref / "missing"):
        with pytest.raises((InvalidBackup, OSError)):
            health.check(*args, reference=ref, scratch=folder)
    assert not (root / health._FILE).exists()
    health.check(*args, reference=ref)
    (root / health._FILE).write_bytes(b"broken")
    view = health.health(root, admin)
    assert view.status == "unavailable" and not view.point
    with pytest.raises(ac.Denied):
        health.check(*args, reference=ref)
    monkeypatch.setattr(health, "disk_usage", lambda _: (_ for _ in ()).throw(OSError()))
    assert not any(n for _, n in health.health(root, admin).storage)


def test_current_admin_and_independent_reference_required(ready, point, monkeypatch):
    args, ref, scratch = point
    root, admin, path, key, expected = args
    for user in [None, ready[2], ready[3]]:
        with pytest.raises((ac.Denied, InvalidBackup)):
            health.health(root, user)
        with pytest.raises((ac.Denied, InvalidBackup)):
            health.check(root, user, path, key, expected, reference=ref)
    with pytest.raises(InvalidBackup):
        health.check(*args, reference=None)
    with pytest.raises(InvalidBackup):
        health.check(*args[:-1], "f" * 64, reference=ref)
    monkeypatch.setattr(health.threading, "active_count", lambda: 2)
    with pytest.raises(InvalidBackup):
        health.check(*args, reference=ref, scratch=scratch)
    assert not (root / health._FILE).exists()
    ac.logout(admin)
    with pytest.raises(ac.Denied):
        health.health(root, admin)


@pytest.mark.parametrize("drill", [False, True])
def test_private_console_no_paths_keys_or_aliases(point, monkeypatch, capsys, drill):
    args, ref, scratch = point
    root, admin, path, key, expected = args
    monkeypatch.chdir(root)
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: True)
    monkeypatch.setattr(console.console, "sign_in", lambda r: admin)
    monkeypatch.setattr(console.console, "_secret", lambda _: key.hex())
    responses = iter(["DRILL" if drill else "CHECK", expected])
    monkeypatch.setattr("builtins.input", lambda _: next(responses))
    command = ["backup", "readiness", "--file", str(path), "--reference", str(ref)]
    monkeypatch.setattr(sys, "argv", command + (["--scratch", str(scratch)] if drill else []))
    assert console.main() == 0
    output = capsys.readouterr()
    assert not output.err and expected in output.out
    assert ("drill passed" in output.out) == drill
    for secret in (key.hex(), str(root), str(ref), str(scratch), str(path), "shift-owner"):
        assert secret not in output.out


def test_receipt_write_failure_keeps_verified_copy(point, monkeypatch):
    args, ref, scratch = point
    root, admin, *_ = args
    first = health.check(*args, reference=ref)
    before = _snapshot(root)

    def broken(*a):
        raise OSError()

    with monkeypatch.context() as patch:
        patch.setattr(health.os, "fsync", broken)
        with pytest.raises(OSError):
            health.check(*args, reference=ref)
    assert before == _snapshot(root) and health.health(root, admin).point == first


def test_history_does_not_depend_on_the_local_receipt(point, tmp_path):
    args, ref, scratch = point
    root, admin, *_ = args
    assert health.health(root, admin).history == "consistent"
    (root / health._FILE).write_bytes(b"damaged")
    assert health.health(root, admin).history == "consistent"
    (tmp_path / "log" / audit.FILENAME).write_bytes(b"damaged")
    view = health.health(root, admin)
    assert view.status == "unavailable" and view.history == "unavailable"
