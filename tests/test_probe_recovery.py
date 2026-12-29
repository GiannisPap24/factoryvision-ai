"""Failure, rollback and authorization checks for local synthetic Demo requests."""

import json
from threading import Event

import pytest
from test_probe_api import request
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api
from test_probe_service import finished

from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker as worker
from factoryvision.inference.capture_probe import CONDITIONS


def run(root, previous=None, condition="dim"):
    return finish(client.CheckRun(root, previous or client.Progress(), (condition,)))


def reopen(root):
    return finish(client.CheckRun(root))


def files(root):
    directory = root / client.DIRECTORY
    return (
        directory / "checks.sqlite3",
        directory / "checks.sqlite3-guard",
        root / client.CHECKPOINT,
    )


@pytest.mark.parametrize("target", ["diagnostics", "parent", "seal", "seal_folder", "id"])
def test_restart_after_loss_never_replaces_files(tmp_path, offline_api, target):
    assert not reopen(tmp_path).rows and not list(tmp_path.iterdir())
    first = run(tmp_path)
    log = tmp_path / client.DIRECTORY
    seal = tmp_path / client.CHECKPOINT
    original = {
        "diagnostics": log,
        "parent": log.parent,
        "seal": seal,
        "seal_folder": seal.parent,
        "id": log / "owner.id",
    }[target]
    preserved = original.rename(tmp_path / "preserved")
    blocked = reopen(tmp_path)
    assert blocked.blocked and blocked.problem == "storage" and not blocked.rows
    assert finish(client.CheckRun(tmp_path, blocked)).blocked
    with pytest.raises(ValueError):
        run(tmp_path, blocked)
    assert run(tmp_path, first).blocked and submissions(offline_api) == 1
    assert not original.exists()
    # An owner returns the exact originals with the same file identities.
    preserved.rename(original)
    restored = finish(client.CheckRun(tmp_path, blocked))
    assert not restored.blocked and restored.rows == first.rows
    assert submissions(offline_api) == 1
    assert run(tmp_path, restored, "bright").current[0].slot == 2


@pytest.mark.parametrize("restore", ["pair", "checkpoint"])
def test_in_place_snapshot_rollback_does_not_authorize_replay(tmp_path, offline_api, restore):
    first = run(tmp_path)
    db, guard, checkpoint = files(tmp_path)
    before = {p: p.read_bytes() for p in (db, guard, checkpoint)}
    assert len(before[checkpoint]) == 32
    second = run(tmp_path, first, "defocus")
    assert len(second.rows) == 2 and checkpoint.read_bytes() != before[checkpoint]
    for path in (db, guard) if restore == "pair" else (checkpoint,):
        path.write_bytes(before[path])
    damaged = {p: p.read_bytes() for p in before}
    assert reopen(tmp_path).blocked and run(tmp_path, first).blocked
    assert all(p.read_bytes() == data for p, data in damaged.items())
    assert submissions(offline_api) == 2


@pytest.mark.parametrize("damage", ["copy", "alias", "short", "oversize", "corrupt", "directory"])
def test_untrusted_or_changed_checkpoint_is_never_repaired(tmp_path, offline_api, damage):
    run(tmp_path)
    _, _, checkpoint = files(tmp_path)
    old = checkpoint.read_bytes()
    if damage in ("copy", "directory"):
        checkpoint.rename(tmp_path / "original")
        if damage == "directory":
            checkpoint.mkdir()
        else:
            checkpoint.write_bytes(old)
    elif damage == "alias":
        (tmp_path / "alias").hardlink_to(checkpoint)
    else:
        checkpoint.write_bytes(
            {"short": old[:31], "oversize": old + b"0", "corrupt": bytes(32)}[damage]
        )
    assert reopen(tmp_path).problem == "storage" and submissions(offline_api) == 1


def test_pre_checkpoint_journal_is_inspectable_without_admission(tmp_path, offline_api):
    db, _, checkpoint = files(tmp_path)
    db.parent.mkdir(parents=True)
    identity = store.initialize(db)
    (db.parent / "owner.id").write_text(identity, encoding="ascii")
    with service.supervise(db, identity) as owner:
        owner.submit(1, "bright")
        expected = finished(owner)
    before = {p: p.read_bytes() for p in db.parent.iterdir()}
    older = reopen(tmp_path)
    assert older.rows == (expected,) and older.problem == "legacy" and older.blocked
    assert finish(client.CheckRun(tmp_path, older)).blocked
    assert run(tmp_path).blocked and not offline_api
    assert not checkpoint.parent.exists()
    assert before == {p: p.read_bytes() for p in db.parent.iterdir()}


@pytest.mark.parametrize("stop", range(1, 7))
def test_lost_power_at_either_seal_blocks_new_work(tmp_path, monkeypatch, stop):
    db, seal = tmp_path / "job.sqlite3", tmp_path / "seal"
    identity = store.initialize(db, checkpoint=seal)
    dispatched = []
    writes = []
    original = store._seal

    def interrupt(file, digest):
        original(file, digest)
        writes.append(file.name)
        if len(writes) == stop:
            raise OSError("private")

    def execute(condition, cancel, charge, *, deadline):
        if charge():
            dispatched.append(condition)
        return worker.Outcome("failed")

    monkeypatch.setattr(store, "_seal", interrupt)
    monkeypatch.setattr(worker, "run", execute)
    with service.supervise(
        db, identity, checkpoint=seal, scope=service.Scope(1, ("dim",))
    ) as owner:
        if stop <= 2:
            with pytest.raises(OSError):
                owner.submit(1, "dim")
        else:
            owner.submit(1, "dim")
            with pytest.raises(store.Unavailable):
                finished(owner)
        with pytest.raises(store.Unavailable):
            owner.submit(1, "dim")
    assert dispatched == (["dim"] if stop > 4 else [])
    with pytest.raises(store.Unavailable), store.open_store(db, identity, checkpoint=seal):
        pytest.fail("A partial transition must block reopening")


def test_second_session_cannot_queue_or_start_another_worker(tmp_path, offline_api, monkeypatch):
    running = Event()

    def hold(condition, cancel, charge, frame, *, deadline):
        assert charge()
        running.set()
        assert cancel.wait(6)
        return worker.Outcome("cancelled")

    monkeypatch.setattr(worker, "run", hold)
    job = client.CheckRun(tmp_path, client.Progress(), CONDITIONS)
    try:
        assert running.wait(5)
        for blocked in (reopen(tmp_path), run(tmp_path)):
            assert blocked.problem == "busy" and blocked.blocked
    finally:
        job.cancel()
        first = finish(job)
    assert first.rows[0].state == "cancelled" and reopen(tmp_path).rows == first.rows
    assert submissions(offline_api) == 1


def test_exclusive_store_and_bound_owner_after_restart(tmp_path, offline_api):
    first = run(tmp_path)
    db, _, checkpoint = files(tmp_path)
    with pytest.raises(store.Unavailable), store.open_store(db, first.identity):
        pytest.fail("Cannot fall back to the old binding")
    with (
        pytest.raises(store.Unavailable),
        store.open_store(db, first.identity, checkpoint=checkpoint),
    ):
        pytest.fail("Cannot omit the profile receipt")
    checkpoint = store.WorkbenchSeals(checkpoint, store.profile_seal(db))
    with (
        pytest.raises(service.Refused, match="forbidden"),
        service.supervise(db, first.identity, checkpoint=checkpoint),
    ):
        pytest.fail("Cannot request unrestricted workbench access")
    with store.open_store(db, first.identity, checkpoint=checkpoint) as ledger:
        assert reopen(tmp_path).problem == "busy"
        ledger.save(store.Record(2, "dim"))
    view = reopen(tmp_path)
    assert view.blocked and view.rows[-1].state == "interrupted"
    assert reopen(tmp_path).rows == view.rows and submissions(offline_api) == 1


def post(owner, slot, condition):
    return request(owner, body=json.dumps({"condition": condition, "slot": slot}).encode())


def test_scoped_http_permissions_are_enforced_by_owner(tmp_path, offline_api):
    db = tmp_path / "checks.sqlite3"
    seal = tmp_path / "seal"
    identity = store.initialize(db, checkpoint=seal)
    denied = (403, {"error": "forbidden"})
    with service.supervise(db, identity, checkpoint=seal, scope=service.Scope()) as reader:
        assert request(reader, "GET", "/v1/probes", b"") == (200, {"records": []})
        assert post(reader, 1, "dim") == denied
        assert request(reader, "POST", "/v1/probes/1/cancel", b"") == denied
    once = service.Scope(1, ("dim",))
    with service.supervise(db, identity, checkpoint=seal, scope=once) as owner:
        assert post(owner, 1, "defocus") == denied
        assert post(owner, 2, "dim") == denied
        assert post(owner, 1, "dim")[0] == 202
        record = finished(owner)
        assert post(owner, 1, "dim") == (200, record.public())
        assert post(owner, 2, "dim") == denied
    with service.supervise(db, identity, checkpoint=seal, scope=once) as stale:
        assert post(stale, 1, "dim") == denied
        assert stale.records() == (record,)
    with service.supervise(
        db, identity, checkpoint=seal, scope=service.Scope(2, CONDITIONS)
    ) as owner:
        assert request(owner, "POST", "/v1/probes/1/cancel", b"") == denied
        assert post(owner, 3, "dim") == denied
        assert post(owner, 2, "reference")[0] == 202
        assert finished(owner, 2).state == "succeeded"
        assert post(owner, 3, "dim")[0] == 202
        assert finished(owner, 3).state == "succeeded"


def test_scope_does_not_authorize_sequence_after_failure(tmp_path, monkeypatch):
    db = tmp_path / "checks.sqlite3"
    identity = store.initialize(db)
    monkeypatch.setattr(worker, "run", lambda *args, deadline: worker.Outcome("failed"))
    with service.supervise(db, identity, scope=service.Scope(1, CONDITIONS)) as owner:
        owner.submit(1, "reference")
        assert finished(owner).state == "failed"
        assert post(owner, 2, "dim")[0] == 403
        assert len(owner.records()) == 1


@pytest.mark.parametrize(
    "slot, plan",
    [(0, ()), (True, ()), (61, CONDITIONS), (1, ("x",)), (2, ["dim"]), (1, ("dim", "dim"))],
)
def test_bad_permission_window_is_rejected(slot, plan):
    with pytest.raises(service.Refused):
        service.Scope(slot, plan)


def test_seal_changed_while_open_blocks_dispatch_and_preserves_damage(tmp_path, monkeypatch):
    db, seal = tmp_path / "live.sqlite3", tmp_path / "seal"
    identity = store.initialize(db, checkpoint=seal)
    dispatched = []

    def damaged(condition, cancel, charge, *, deadline):
        seal.write_bytes(bytes(32))
        if charge():
            dispatched.append(condition)
        return worker.Outcome("failed")

    monkeypatch.setattr(worker, "run", damaged)
    with service.supervise(
        db, identity, checkpoint=seal, scope=service.Scope(1, ("dim",))
    ) as owner:
        owner.submit(1, "dim")
        with pytest.raises(store.Unavailable):
            finished(owner)
    assert seal.read_bytes() == bytes(32) and not dispatched
    with pytest.raises(store.Unavailable), store.open_store(db, identity, checkpoint=seal):
        pytest.fail("Changed seal was accepted")


def test_no_provisioning_after_incomplete_initialization(tmp_path, offline_api, monkeypatch):
    with monkeypatch.context() as patch:

        def interrupted(*args, **kwargs):
            raise OSError("private")

        patch.setattr(store, "initialize", interrupted)
        assert run(tmp_path).problem == "storage"
    assert reopen(tmp_path).blocked and run(tmp_path).blocked
    assert not any(path.exists() for path in files(tmp_path)) and not offline_api
