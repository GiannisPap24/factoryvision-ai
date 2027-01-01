"""Retention boundaries for runner-owned, disposable 6A.20 workspaces."""

import os
from pathlib import Path
from threading import Event

import pytest
from test_inference_rehearsal import offline_listener as offline_listener

from factoryvision import inference_rehearsal as api
from factoryvision import stability as runner
from factoryvision.inference import api_rehearsal as rehearsal
from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store
from factoryvision.inference import stability as report


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(rehearsal, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(rehearsal, "_UNCONFIRMED_DIRECTORY", Event())
    monkeypatch.setattr(store, "_observed", {})
    monkeypatch.setattr(store, "_disposable", {})
    monkeypatch.setattr(accounts, "_PROTECTED", set())
    monkeypatch.setattr(service, "_CLEANUP_UNCERTAIN", Event())


def journal(root):
    path = root / rehearsal.JOURNAL
    path.parent.mkdir(parents=True)
    seal = store.RehearsalSeal(root / rehearsal.SEAL)
    return path, store.initialize(path, checkpoint=seal), seal


def commit(path, identity, seal):
    with store.open_store(path, identity, checkpoint=seal) as log:
        log.save(store.Record(1, "reference"))
        log.save(store.Record(1, "reference", "cancelled"))


def snapshot(path, seal):
    return {p: p.read_bytes() for p in (path, path.with_name(path.name + "-guard"), seal.path)}


def test_caller_supplied_locations_still_fill_the_retained_budget(tmp_path):
    original = tmp_path / "fv-rehearsal-owner"
    first = journal(original)
    path, identity, seal = first
    earlier = snapshot(path, seal)
    commit(*first)
    for i in range(1, 128):
        journal(tmp_path / str(i))
    previous = store._observed.copy()
    assert len(previous) == store._MAX_LOCATIONS == 128
    with pytest.raises(store.Unavailable):
        journal(tmp_path / "fv-rehearsal-untrusted")
    assert not (tmp_path / "fv-rehearsal-untrusted" / rehearsal.JOURNAL).exists()
    with store.open_store(path, identity, checkpoint=seal) as log:
        assert log.records[1].state == "cancelled"
    for p, data in earlier.items():
        p.write_bytes(data)
    with pytest.raises(store.Unavailable), store.open_store(path, identity, checkpoint=seal):
        pytest.fail("accepted rollback of the oldest location")
    assert store._observed == previous and not store._disposable


def test_temporary_journal_retains_same_process_rollback_guard():
    with pytest.raises(store.Unavailable), rehearsal._disposable_workspace() as workspace:
        path, identity, seal = journal(workspace.root)
        prior = snapshot(path, seal)
        commit(path, identity, seal)
        assert not store._observed
        assert store._disposable[store._location(path)][0] == 1
        with pytest.raises(store.Unavailable):
            store.require_unused_location(path)
        for p, data in prior.items():
            p.write_bytes(data)
        with store.open_store(path, identity, checkpoint=seal):
            pytest.fail("accepted earlier state inside a disposable workspace")
    assert snapshot(path, seal) == prior and store._disposable
    with pytest.raises(rehearsal.CleanupUnconfirmed), rehearsal._disposable_workspace():
        pytest.fail("retried after unresolved recovery")


def test_no_overlapping_disposable_owners_or_broad_registry_reset(tmp_path):
    protected = tmp_path / "existing" / accounts.DIRECTORY
    accounts._PROTECTED.add(protected)
    with pytest.raises(KeyboardInterrupt), rehearsal._disposable_workspace() as workspace:
        with pytest.raises(service.Refused, match="busy"), rehearsal._disposable_workspace():
            pytest.fail("second owner")
        assert accounts.protected(workspace.root)
        journal(tmp_path / "other")
        assert len(store._observed) == 1
        raise KeyboardInterrupt
    assert workspace.root.exists() and protected in accounts._PROTECTED
    assert store._disposable and len(store._observed) == 1


def test_reserved_path_cannot_be_provisioned_as_an_ordinary_journal():
    with pytest.raises(KeyboardInterrupt), rehearsal._disposable_workspace() as workspace:
        path = workspace.root / rehearsal.JOURNAL
        path.parent.mkdir(parents=True)
        with pytest.raises(store.Unavailable):
            store.require_unused_location(path)
        for checkpoint in (None, path.with_suffix(".seal")):
            with pytest.raises(store.Unavailable):
                store.initialize(path, checkpoint=checkpoint)
        assert not path.exists()
        raise KeyboardInterrupt


def test_240_sealed_disposals_leave_the_oldest_history_intact(tmp_path):
    retained = journal(tmp_path / "existing")
    commit(*retained)
    previous = store._observed.copy()
    for _ in range(240):
        with rehearsal._disposable_workspace() as workspace:
            root = workspace.root
            path, identity, seal = journal(root)
            prepare_files(workspace, identity)
            commit(path, identity, seal)
            with store.open_store(path, identity, checkpoint=seal) as log:
                assert log.records[1].state == "cancelled"
        assert not root.exists() and not store._disposable
        assert not accounts._PROTECTED and store._observed == previous
    path, identity, seal = retained
    with store.open_store(path, identity, checkpoint=seal) as log:
        assert log.records[1].state == "cancelled"


def prepare_files(workspace, identity):
    # Storage-only cases need the two expected file identities, no login or worker.
    folder = workspace.root / accounts.DIRECTORY
    folder.mkdir()
    (folder / "accounts.sqlite3").write_bytes(b"fixture")
    (workspace.root / accounts._MARKER).write_bytes(b"marker")
    workspace.remember_files(identity)


@pytest.mark.parametrize("collision", ["account", "journal"])
def test_reservation_cannot_adopt_previously_protected_path(tmp_path, monkeypatch, collision):
    root = tmp_path / "new"
    root.mkdir()
    monkeypatch.setattr(rehearsal, "mkdtemp", lambda **kw: str(root))
    if collision == "account":
        accounts._PROTECTED.add(root / accounts.DIRECTORY)
    else:
        store._observed[store._location(root / rehearsal.JOURNAL)] = (1, b"x" * 32)
    previous = store._observed.copy(), accounts._PROTECTED.copy()
    with pytest.raises(service.Refused), rehearsal._disposable_workspace():
        pytest.fail("collision")
    assert not root.exists() and not store._disposable
    assert (store._observed, accounts._PROTECTED) == previous


def test_invalid_temporary_parent_is_rejected_before_creation(monkeypatch):
    monkeypatch.setattr(rehearsal, "gettempdir", lambda: "Z:relative")
    monkeypatch.setattr(rehearsal, "mkdtemp", lambda **kw: pytest.fail("created"))
    with pytest.raises(ValueError), rehearsal._disposable_workspace():
        pytest.fail("invalid parent")


def test_missing_identity_after_creation_does_not_allocate_again(tmp_path, monkeypatch):
    def unreadable(path, *, folder):
        assert path.parent == tmp_path and folder
        raise OSError("private")

    monkeypatch.setattr(rehearsal, "_identity", unreadable)
    spec = report.plan("check")
    for _ in range(2):
        raw = runner.run("check", spec["plan_sha256"])
        _, rows, summary = report.review(raw)
        assert not rows and summary["stop"] == "cleanup"
        assert b"private" not in raw
    (unknown,) = tmp_path.iterdir()
    assert unknown.is_dir() and not store._observed


@pytest.mark.skipif(os.name != "nt", reason="Windows job and offline listener")
def test_full_retained_registry_and_disposable_commands_are_independent(
    tmp_path, offline_listener, monkeypatch
):
    retained = journal(tmp_path / "retained")
    commit(*retained)
    monkeypatch.setattr(store, "_MAX_LOCATIONS", 1)
    protected = tmp_path / "retained" / accounts.DIRECTORY
    accounts._PROTECTED.add(protected)
    previous = store._observed.copy()
    before = set(tmp_path.iterdir())
    assert api.self_check()["reopened_status_only"]
    assert runner._cycle(False)[0] == "succeeded"
    assert runner._cycle(True)[0] == "cancelled"
    assert not store._disposable and store._observed == previous
    assert {protected} == accounts._PROTECTED and set(tmp_path.iterdir()) == before
    path, identity, seal = retained
    with store.open_store(path, identity, checkpoint=seal) as log:
        assert log.records[1].state == "cancelled"
    with pytest.raises(store.Unavailable):
        journal(tmp_path / "cannot-evict")


@pytest.mark.parametrize(
    "change", ["unexpected", "replacement", "interrupt", "live", "uncertain", "pending", "rollback"]
)
def test_failed_disposal_retains_evidence_and_blocks_new_work(tmp_path, monkeypatch, change):
    with (
        pytest.raises(rehearsal.CleanupUnconfirmed),
        rehearsal._disposable_workspace() as workspace,
    ):
        root = workspace.root
        path, identity, seal = journal(root)
        folder = root / accounts.DIRECTORY
        prepare_files(workspace, identity)
        original = snapshot(path, seal)
        if change == "pending":
            with store.open_store(path, identity, checkpoint=seal) as log:
                log.save(store.Record(1, "reference"))
        else:
            commit(path, identity, seal)
        if change == "rollback":
            for name, content in original.items():
                name.write_bytes(content)
        before = snapshot(path, seal)
        if change == "unexpected":
            sentinel = folder / "retained"
            sentinel.write_bytes(b"owned elsewhere")
        elif change == "replacement":
            saved = seal.path.rename(tmp_path / "original")
            seal.path.write_bytes(saved.read_bytes())
        elif change == "interrupt":

            def interrupted(*args):
                raise KeyboardInterrupt

            monkeypatch.setattr(Path, "unlink", interrupted)
        elif change == "live":
            session = accounts.Session()
            grant = accounts._Grant(folder / "accounts.sqlite3", "demo", "operator", b"x" * 16, 0)
            monkeypatch.setattr(accounts, "_SESSIONS", {session: grant})
        elif change == "uncertain":
            service._CLEANUP_UNCERTAIN.set()
    if change == "unexpected":
        assert sentinel.read_bytes() == b"owned elsewhere"
    assert snapshot(path, seal) == before and store._disposable and accounts.protected(root)
    spec = report.plan("check")
    raw = runner.run("check", spec["plan_sha256"])
    assert report.review(raw)[-1]["stop"] == "cleanup"
    assert not report.review(raw)[1] and root.name.encode() not in raw
    assert snapshot(path, seal) == before


@pytest.mark.skipif(os.name != "nt", reason="Windows job and offline listener")
def test_status_only_mismatch_cannot_release_evidence_or_retry(
    tmp_path, offline_listener, monkeypatch
):
    actual = api.Channel.status

    def changed(channel):
        if channel.endpoint.submit_token is None:
            return 404, {}
        return actual(channel)

    monkeypatch.setattr(api.Channel, "status", changed)
    with pytest.raises(runner._Stop, match="reopen"):
        runner._cycle(False)
    (root,) = tmp_path.iterdir()
    assert (root / rehearsal.JOURNAL).is_file()
    assert accounts.protected(root) and store._disposable
    with pytest.raises(runner._Stop, match="cleanup"):
        runner._cycle(False)
    assert list(tmp_path.iterdir()) == [root]
