"""Synthetic request accounting, concurrency and recovery with a temporary local store."""

import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier, Event

import pytest

from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker as worker
from factoryvision.inference.capture_probe import CONDITIONS, measure_condition


@pytest.fixture
def journal(tmp_path):
    path = tmp_path / "requests.sqlite3"
    return path, store.initialize(path)


def finished(owner, slot=1):
    until = time.monotonic() + 10
    while time.monotonic() < until:
        result = owner.status(slot)
        if result.state in store.TERMINAL:
            return result
        time.sleep(0.005)
    pytest.fail("No terminal outcome")


def test_isolated_measurements_restart_and_no_repeat(journal, monkeypatch):
    outcomes = []
    with service.supervise(*journal) as owner:
        for index, condition in enumerate(CONDITIONS, start=1):
            assert owner.submit(index, condition).state == "reserved"
            result = finished(owner, index)
            assert result.state == "succeeded" and result.charged
            assert (result.luma, result.contrast) == measure_condition(condition)
            outcomes.append(result)
    with pytest.raises(store.Unavailable):
        owner.status(1)
    monkeypatch.setattr(worker, "run", lambda *a, deadline: pytest.fail("unexpected worker"))
    with service.supervise(*journal) as owner:
        for record in outcomes:
            assert owner.submit(record.slot, record.condition) == record
            assert owner.cancel(record.slot) == record
            assert owner.status(record.slot) == record


def test_concurrent_claim_and_busy_never_reserve_another_slot(journal, monkeypatch):
    barrier, done = Barrier(6), Event()
    calls = []

    def delayed(condition, cancel, charge, *, deadline):
        calls.append(condition)
        assert charge()
        assert done.wait(timeout=5)
        return worker.Outcome("succeeded", (1.0, 2.0))

    def submit():
        barrier.wait(timeout=5)
        return owner.submit(64, "dim").state

    monkeypatch.setattr(worker, "run", delayed)
    with service.supervise(*journal) as owner, ThreadPoolExecutor(max_workers=6) as pool:
        try:
            states = [f.result(timeout=5) for f in [pool.submit(submit) for _ in range(6)]]
            assert set(states) <= {"reserved", "dispatched"} and "reserved" in states
            with pytest.raises(service.Refused, match="conflict"):
                owner.submit(64, "bright")
            with pytest.raises(service.Refused, match="busy"):
                owner.submit(2, "bright")
            with pytest.raises(service.Refused, match="not_found"):
                owner.cancel(2)
            with pytest.raises(service.Refused, match="not_found"):
                owner.status(2)
        finally:
            done.set()
        assert finished(owner, 64).luma == 1
        assert calls == ["dim"]
        assert owner.submit(2, "bright")
        assert finished(owner, 2).state == "succeeded"


@pytest.mark.parametrize("charged", [False, True])
def test_cancel_before_or_after_dispatch_preserves_charge(journal, monkeypatch, charged):
    entered, finish = Event(), Event()

    def hold(condition, cancel, charge, *, deadline):
        if charged:
            assert charge()
        entered.set()
        assert finish.wait(timeout=5) and cancel.is_set()
        if not charged:
            assert not charge()
        return worker.Outcome("succeeded", (1.0, 2.0))

    monkeypatch.setattr(worker, "run", hold)
    with service.supervise(*journal) as owner:
        owner.submit(1, "reference")
        try:
            assert entered.wait(timeout=5)
            row = owner.cancel(1)
            assert row.state == "cancelling" and row.charged == charged
            assert owner.cancel(1) == owner.submit(1, "reference") == row
            with pytest.raises(service.Refused, match="busy"):
                owner.submit(2, "dim")
        finally:
            finish.set()
        assert finished(owner) == store.Record(1, "reference", "cancelled", int(charged))
    with service.supervise(*journal) as owner:
        assert owner.submit(1, "reference").state == "cancelled"


def test_invalid_inputs_and_store_identity(journal):
    path, _ = journal
    with pytest.raises(store.Unavailable):
        store.initialize(path)
    with pytest.raises(store.Unavailable), service.supervise(path, "f" * 32):
        pytest.fail()
    with service.supervise(*journal) as owner:
        with pytest.raises(sqlite3.OperationalError, match="locked"), service.supervise(*journal):
            pytest.fail()
        for value in (0, -1, 65, True, "1", 1.0):
            with pytest.raises(service.Refused, match="invalid_request"):
                owner.submit(value, "dim")
        for value in (False, None, "image", ["dim"], ""):
            with pytest.raises(service.Refused, match="invalid_request"):
                owner.submit(1, value)


def test_failed_launch_is_terminal(journal, monkeypatch):
    def failed(*args):
        raise RuntimeError("private")

    monkeypatch.setattr(service.Thread, "start", failed)
    with service.supervise(*journal) as owner:
        record = owner.submit(1, "reference")
        assert record.state == "failed" and not record.charged
        assert owner.submit(1, "reference") == record


@pytest.mark.parametrize("failed_commit", [1, 2, 3])
def test_power_loss_after_guard_write_blocks_restored_store(journal, monkeypatch, failed_commit):
    original = store._seal
    count, dispatched = 0, []

    def interrupted(*args):
        nonlocal count
        count += 1
        original(*args)
        if count == failed_commit:
            raise OSError("private")

    def exercise(condition, cancel, charge, *, deadline):
        if charge():
            dispatched.append(condition)
        return worker.Outcome("failed")

    monkeypatch.setattr(store, "_seal", interrupted)
    monkeypatch.setattr(worker, "run", exercise)
    with service.supervise(*journal) as owner:
        if failed_commit == 1:
            with pytest.raises(OSError):
                owner.submit(1, "dim")
        else:
            owner.submit(1, "dim")
            with pytest.raises(store.Unavailable):
                finished(owner)
        with pytest.raises(store.Unavailable):
            owner.submit(1, "dim")
    assert dispatched == (["dim"] if failed_commit == 3 else [])
    with pytest.raises(store.Unavailable), service.supervise(*journal):
        pytest.fail()


@pytest.mark.parametrize("damage", ["guard", "journal", "stale", "hardlink", "schema"])
def test_missing_foreign_or_stale_database_refuses_admission(journal, damage):
    path, _ = journal
    witness = path.with_name(path.name + "-guard")
    old = path.read_bytes()
    with service.supervise(*journal) as owner:
        owner.submit(1, "dim")
        assert finished(owner).state == "succeeded"
    if damage == "stale":
        path.write_bytes(old)
    elif damage == "schema":
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE unrelated(note TEXT)")
        db.close()
    elif damage == "hardlink":
        path.with_suffix(".alias").hardlink_to(witness)
    else:
        target = path if damage == "journal" else witness
        target.rename(target.with_name("preserved"))
    with pytest.raises(store.Unavailable), service.supervise(*journal):
        pytest.fail()
    if damage in ("guard", "journal"):
        assert not target.exists()


def test_copy_of_both_files_is_not_a_second_authority(journal):
    path, identity = journal
    copy = path.with_name("copy.sqlite3")
    for suffix in ("", "-guard"):
        copy.with_name(copy.name + suffix).write_bytes(
            path.with_name(path.name + suffix).read_bytes()
        )
    with pytest.raises(store.Unavailable), service.supervise(copy, identity):
        pytest.fail()
    with service.supervise(*journal) as owner:
        assert owner.submit(1, "bright").state == "reserved"
        assert finished(owner).luma == 160


def test_no_overwriting_terminal_or_unrelated_rows(journal):
    with store.open_store(*journal) as ledger:
        first = store.Record(1, "dim")
        ledger.save(first)
        with pytest.raises(store.Unavailable):
            ledger.save(replace(first, condition="defocus", state="failed"))
        with pytest.raises(store.Unavailable):
            ledger.save(replace(first, state="succeeded", luma=5.0, contrast=2.0))
        ledger.save(replace(first, state="failed"))
        with pytest.raises(store.Unavailable):
            ledger.save(first)


def test_worker_exception_blocks_all_new_work_across_restart(journal, monkeypatch):
    def interrupted(condition, cancel, charge, *, deadline):
        assert charge()
        raise RuntimeError("private details")

    monkeypatch.setattr(service, "_CLEANUP_UNCERTAIN", Event())
    monkeypatch.setattr(worker, "run", interrupted)
    with service.supervise(*journal) as owner:
        owner.submit(1, "dim")
        assert finished(owner).state == "unknown"
    with service.supervise(*journal) as owner:
        assert owner.submit(1, "dim").state == "unknown"
        with pytest.raises(service.Refused, match="reconciliation_required"):
            owner.submit(2, "reference")


def test_shutdown_waits_for_confirmed_cleanup(journal, monkeypatch):
    stopped = Event()

    def hold(condition, cancel, charge, *, deadline):
        assert cancel.wait(5)
        assert not charge()
        stopped.set()
        return worker.Outcome("cancelled")

    monkeypatch.setattr(worker, "run", hold)
    with service.supervise(*journal) as owner:
        owner.submit(1, "dim")
    assert stopped.is_set()
    with service.supervise(*journal) as owner:
        assert owner.status(1).state == "cancelled"
