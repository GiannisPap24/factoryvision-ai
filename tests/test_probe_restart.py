"""Restart checks use disposable synthetic workspaces and isolated local profiles."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_client import offline_api as offline_api
from test_probe_client import submissions
from test_probe_recovery import files, reopen, run
from test_probe_ui import enter, settle
from test_review_app import button

from factoryvision import probe_api
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker


def restart(monkeypatch):
    # Other tests use an actual second interpreter. Here isolate each failure point.
    monkeypatch.setattr(store, "_observed", {})


def snapshot(root):
    return {p: p.read_bytes() for p in files(root)}


def restore(saved):
    for path, data in saved.items():
        path.write_bytes(data)


def test_joint_rollback_after_restart_rejects_both_refresh_and_submit(
    tmp_path, offline_api, monkeypatch
):
    first = run(tmp_path)
    before = snapshot(tmp_path)
    second = run(tmp_path, first, "bright")
    current = snapshot(tmp_path)
    assert len(second.rows) == 2
    restore(before)
    restart(monkeypatch)
    calls = len(offline_api)
    assert reopen(tmp_path).problem == "storage"
    assert run(tmp_path, first, "bright").blocked
    assert snapshot(tmp_path) == before and len(offline_api) == calls
    restore(current)
    assert reopen(tmp_path).rows == second.rows
    assert submissions(offline_api) == 2


def test_both_folders_missing_after_restart_cannot_start_over(tmp_path, offline_api, monkeypatch):
    first = run(tmp_path)
    originals = [tmp_path / client.DIRECTORY.parent, tmp_path / client.CHECKPOINT.parent]
    moved = [p.rename(tmp_path / str(i)) for i, p in enumerate(originals)]
    restart(monkeypatch)
    assert reopen(tmp_path).blocked and run(tmp_path).blocked
    assert all(not p.exists() for p in originals)
    for saved, original in zip(moved, originals, strict=True):
        saved.rename(original)
    assert reopen(tmp_path).rows == first.rows and submissions(offline_api) == 1


def test_profile_storage_only_on_explicit_run(tmp_path, offline_api):
    profile = Path(os.environ["LOCALAPPDATA"])
    assert not reopen(tmp_path).blocked and not list(profile.iterdir())
    view = run(tmp_path)
    assert not view.blocked
    (receipt,) = [p for p in profile.rglob("*") if p.is_file()]
    assert len(receipt.read_bytes()) == 32
    assert receipt.read_bytes() == (tmp_path / client.CHECKPOINT).read_bytes()
    assert view.identity not in str(receipt.relative_to(profile))
    assert str(tmp_path.name) not in str(receipt.relative_to(profile))


@pytest.mark.parametrize(
    "damage", ["missing", "folder", "short", "long", "corrupt", "copy", "alias", "directory"]
)
def test_missing_or_changed_receipt_never_repairs_or_downgrades(
    tmp_path, offline_api, monkeypatch, damage
):
    first = run(tmp_path)
    current = snapshot(tmp_path)
    receipt = store.profile_seal(files(tmp_path)[0])
    saved = receipt.read_bytes()
    if damage == "folder":
        receipt.parent.rename(receipt.parent.with_name("preserved"))
    elif damage in {"missing", "copy", "directory"}:
        receipt.rename(receipt.with_name("preserved"))
        if damage == "copy":
            receipt.write_bytes(saved)
        if damage == "directory":
            receipt.mkdir()
    elif damage == "alias":
        receipt.with_name("alias").hardlink_to(receipt)
    else:
        receipt.write_bytes({"short": b"x", "long": saved + b"x", "corrupt": bytes(32)}[damage])
    damaged = receipt.read_bytes() if receipt.is_file() else None
    restart(monkeypatch)
    assert reopen(tmp_path).problem == "storage" and run(tmp_path, first).blocked
    assert snapshot(tmp_path) == current and submissions(offline_api) == 1
    if damaged is not None:
        assert receipt.read_bytes() == damaged
    else:
        assert not receipt.is_file()


@pytest.mark.parametrize("profile", [None, "relative", "missing", "inside"])
def test_unusable_profile_cannot_fall_back_to_workspace(
    tmp_path, offline_api, monkeypatch, profile
):
    if profile is None:
        monkeypatch.delenv("LOCALAPPDATA")
    else:
        value = {"relative": ".", "missing": tmp_path / "missing", "inside": tmp_path}[profile]
        monkeypatch.setenv("LOCALAPPDATA", str(value))
    assert reopen(tmp_path).blocked and run(tmp_path).blocked
    assert not list(tmp_path.iterdir()) and not offline_api


def test_previous_three_file_binding_is_view_only_without_enrolment(
    tmp_path, offline_api, monkeypatch
):
    db, _, seal = files(tmp_path)
    db.parent.mkdir(parents=True)
    seal.parent.mkdir()
    identity = store.initialize(db, checkpoint=seal)
    (db.parent / "owner.id").write_text(identity, encoding="ascii")
    with store.open_store(db, identity, checkpoint=seal) as log:
        log.save(store.Record(1, "bright"))
        log.save(store.Record(1, "bright", "failed"))
    original = snapshot(tmp_path)
    restart(monkeypatch)
    old = reopen(tmp_path)
    assert old.problem == "legacy" and old.blocked
    assert old.rows == (store.Record(1, "bright", "failed"),)
    assert run(tmp_path).blocked and not offline_api
    assert not store.profile_seal(db).parent.exists() and snapshot(tmp_path) == original


@pytest.mark.parametrize("stop", range(1, 10))
def test_failure_at_each_flush_blocks_reopen_before_worker_can_replay(
    tmp_path, offline_api, monkeypatch, stop
):
    path, identity, seals = client._journal(tmp_path, None, create=True)
    previous = reopen(tmp_path)
    flush = store._seal
    writes = []
    starts = []

    def interrupt(file, digest):
        flush(file, digest)
        writes.append(Path(file.name))
        if len(writes) == stop:
            raise OSError("private")

    def measure(condition, cancel, charge, frame, *, deadline):
        if charge():
            starts.append(condition)
        return probe_worker.Outcome("failed")

    with monkeypatch.context() as patch:
        patch.setattr(store, "_seal", interrupt)
        patch.setattr(probe_worker, "run", measure)
        assert run(tmp_path, previous).blocked
    assert writes == ([seals.profile, seals.workspace, files(tmp_path)[1]] * 3)[:stop]
    assert starts == (["dim"] if stop > 6 else [])
    restart(monkeypatch)
    assert reopen(tmp_path).blocked and run(tmp_path, previous).blocked
    with pytest.raises(store.Unavailable), store.open_store(path, identity, checkpoint=seals):
        pytest.fail("A failed write cannot enable dispatch")
    assert submissions(offline_api) == 1


def test_profile_advance_survives_lost_reply_and_new_session(source_app, offline_api, monkeypatch):
    at, engine = source_app
    root = engine.root
    first = run(root)
    old = snapshot(root)
    send = probe_api._call

    def lost(*args):
        reply = send(*args)
        if args[1] == "POST":
            raise TimeoutError
        return reply

    with monkeypatch.context() as patch:
        patch.setattr(probe_api, "_call", lost)
        assert run(root, first, "bright").blocked
    current = snapshot(root)
    restore(old)
    restart(monkeypatch)
    assert enter(at).problem == "storage"
    assert button(at, "Run checks").disabled and not at.get("download_button")
    assert any("Windows profile" in error.value for error in at.error)
    restore(current)
    button(at, "Refresh log").click().run()
    assert len(settle(at).rows) == 2 and not button(at, "Run checks").disabled
    assert submissions(offline_api) == 2


def test_fresh_interpreter_rejects_joint_rollback_before_recovery(tmp_path, offline_api):
    first = run(tmp_path)
    old = snapshot(tmp_path)
    assert len(run(tmp_path, first, "bright").rows) == 2
    current = snapshot(tmp_path)
    check = """
from pathlib import Path
from factoryvision.inference import probe_client as client, probe_store as store
path, identity, seals = client._journal(Path.cwd(), None, create=False)
try:
    with store.open_store(path, identity, checkpoint=seals) as journal:
        print(len(journal.records))
except store.Unavailable:
    print("blocked")
"""

    def inspect():
        return subprocess.check_output(
            [sys.executable, "-I", "-B", "-c", check], cwd=tmp_path, timeout=15
        ).strip()

    assert inspect() == b"2"
    restore(old)
    assert inspect() == b"blocked" and snapshot(tmp_path) == old
    restore(current)
    assert inspect() == b"2" and submissions(offline_api) == 2


@pytest.mark.parametrize("cut", [1, 2, 3, 4])
def test_abrupt_exit_before_and_after_reservation_commit(tmp_path, offline_api, monkeypatch, cut):
    # Terminate only this test's disposable interpreter. No worker or listener.
    code = """
import os, sys
from pathlib import Path
from factoryvision.inference import probe_client as client, probe_store as store
path, identity, seals = client._journal(Path.cwd(), None, create=True)
flush = store._seal
writes = []
def stop(file, digest):
    flush(file, digest)
    writes.append(1)
    if len(writes) == int(sys.argv[1]):
        os._exit(73)
store._seal = stop
with store.open_store(path, identity, checkpoint=seals) as log:
    log.save(store.Record(1, "dim"))
    os._exit(74)
"""
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(cut)],
        cwd=tmp_path,
        timeout=15,
        check=False,
    )
    assert proc.returncode == (73 if cut < 4 else 74)
    restart(monkeypatch)
    view = reopen(tmp_path)
    assert view.blocked
    if cut < 4:
        assert view.problem == "storage" and not view.rows
    else:
        assert view.rows == (store.Record(1, "dim", "interrupted"),)
    assert reopen(tmp_path).blocked and submissions(offline_api) == 0


def test_changed_receipt_blocks_dispatch_without_repair(tmp_path, offline_api, monkeypatch):
    db, _, _ = client._journal(tmp_path, None, create=True)
    receipt = store.profile_seal(db)
    resumed = []

    def damage(condition, cancel, charge, frame, *, deadline):
        receipt.write_bytes(bytes(32))
        if charge():
            resumed.append(condition)
        return probe_worker.Outcome("failed")

    monkeypatch.setattr(probe_worker, "run", damage)
    assert run(tmp_path, reopen(tmp_path)).blocked
    restart(monkeypatch)
    assert not resumed and reopen(tmp_path).blocked and receipt.read_bytes() == bytes(32)
