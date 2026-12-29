"""Process-wide limits for the synthetic API. Use only disposable local journals."""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from types import SimpleNamespace

import pytest
from test_probe_api import request
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api
from test_probe_service import finished

from factoryvision import probe_api as api
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker as worker


def journal(tmp_path, name):
    path = tmp_path / (name + ".sqlite3")
    return path, store.initialize(path)


def test_other_journal_is_busy_without_spending_a_slot(tmp_path, monkeypatch):
    entered, release = Event(), Event()

    def hold(condition, cancel, charge, *, deadline):
        assert charge()
        entered.set()
        assert release.wait(5)
        return worker.Outcome("failed")

    monkeypatch.setattr(worker, "run", hold)
    with (
        service.supervise(*journal(tmp_path, "one")) as a,
        service.supervise(*journal(tmp_path, "two")) as b,
    ):
        try:
            assert request(a)[0] == 202 and entered.wait(5)
            assert request(b) == (429, {"error": "busy"})
            assert request(b, "GET", "/v1/probes", b"") == (200, {"records": []})
            assert request(a)[1]["state"] == "dispatched"
            assert request(a, "POST", "/v1/probes/1/cancel", b"")[0] == 202
            assert request(b)[0] == 429
        finally:
            release.set()
        assert finished(a).state == "cancelled"
        assert request(b)[0] == 202 and finished(b).state == "failed"


def test_final_receive_at_deadline_never_reaches_service(tmp_path, monkeypatch):
    now = [0.0]
    receive = api._Handler._receive

    def slow_body(self, limit):
        chunk = receive(self, limit)
        if chunk.endswith(b"}"):
            now[0] = 2.0
        return chunk

    monkeypatch.setattr(api, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(api._Handler, "_receive", slow_body)
    with service.supervise(*journal(tmp_path, "late")) as owner:
        assert request(owner) == (408, {"error": "request_timeout"})
        assert not owner.records()


def test_listener_capacity_rejects_before_open_and_recovers(tmp_path):
    a, b, c = [journal(tmp_path, name) for name in ("one", "two", "three")]
    with api.serve(*a):
        with api.serve(*b), pytest.raises(service.Refused, match="busy"), api.serve(*c):
            pytest.fail("A third listener was admitted")
        with api.serve(*c) as endpoint:
            assert endpoint.port > 0


def test_slow_reservation_exhausts_worker_budget(tmp_path, monkeypatch):
    now = [0.0]
    clock = SimpleNamespace(monotonic=lambda: now[0])
    monkeypatch.setattr(worker, "time", clock)
    save = store._Store.save

    def slow(log, row):
        save(log, row)
        if row.state == "reserved":
            now[0] += 5.0

    monkeypatch.setattr(store._Store, "save", slow)
    with service.supervise(*journal(tmp_path, "reserve")) as owner:
        assert owner.submit(1, "dim").state == "timed_out"
        assert finished(owner) == store.Record(1, "dim", "timed_out")
        assert owner.submit(1, "dim") == owner.status(1)


def test_simultaneous_requests_on_different_journals_have_one_winner(tmp_path, monkeypatch):
    barrier, release = Barrier(2), Event()
    starts = []

    def hold(condition, cancel, charge, *, deadline):
        starts.append(condition)
        assert release.wait(5)
        return worker.Outcome("failed")

    def submit(owner):
        barrier.wait(5)
        return request(owner)[0]

    monkeypatch.setattr(worker, "run", hold)
    with (
        service.supervise(*journal(tmp_path, "one")) as a,
        service.supervise(*journal(tmp_path, "two")) as b,
        ThreadPoolExecutor(max_workers=2) as pool,
    ):
        try:
            jobs = [pool.submit(submit, owner) for owner in (a, b)]
            replies = [job.result(timeout=5) for job in jobs]
            assert sorted(replies) == [202, 429]
            winner, other = (a, b) if replies[0] == 202 else (b, a)
            assert request(winner)[1]["state"] == "reserved" and not other.records()
        finally:
            release.set()
        assert finished(winner).state == "failed"
        assert starts == ["dim"]
        # An existing record stays readable while the other journal has the permit.
        release.clear()
        try:
            assert request(other)[0] == 202
            assert request(winner)[0] == 200 and request(winner)[1]["state"] == "failed"
        finally:
            release.set()


@pytest.mark.parametrize("stage", ["open", "start"])
def test_failed_listener_setup_returns_capacity(tmp_path, monkeypatch, stage):
    a, b, c = [journal(tmp_path, name) for name in ("one", "two", "three")]
    with api.serve(*a):
        with monkeypatch.context() as patch:
            if stage == "open":
                b = b[0], "invalid"
            else:

                def fail(thread):
                    raise RuntimeError("no thread")

                patch.setattr(api.Thread, "start", fail)
            with pytest.raises((store.Unavailable, RuntimeError)), api.serve(*b):
                pytest.fail("Invalid setup succeeded")
        with api.serve(*c) as endpoint:
            assert endpoint.port > 0


@pytest.mark.parametrize("stage", ["reserve", "thread", "dispatch", "terminal"])
def test_failed_writes_or_thread_creation_do_not_leak_the_permit(tmp_path, monkeypatch, stage):
    save = store._Store.save

    def fail(log, row):
        if (
            row.state
            == {"reserve": "reserved", "dispatch": "dispatched", "terminal": "failed"}[stage]
        ):
            raise OSError("private")
        return save(log, row)

    def failed_start(thread):
        raise RuntimeError("private")

    def measure(condition, cancel, charge, *, deadline):
        charge()
        return worker.Outcome("failed")

    monkeypatch.setattr(worker, "run", measure)
    with (
        service.supervise(*journal(tmp_path, "one")) as first,
        service.supervise(*journal(tmp_path, "two")) as second,
    ):
        with monkeypatch.context() as patch:
            if stage == "thread":
                patch.setattr(service.Thread, "start", failed_start)
                assert first.submit(1, "dim").state == "failed"
            else:
                patch.setattr(store._Store, "save", fail)
                if stage == "reserve":
                    assert request(first) == (503, {"error": "store_unavailable"})
                else:
                    first.submit(1, "dim")
                    with pytest.raises(store.Unavailable):
                        finished(first)
        assert request(second)[0] == 202
        assert finished(second).state == "failed"


@pytest.mark.parametrize("kind", ["exception", "unverified", "bad_reply"])
def test_cleanup_uncertainty_stops_new_work_even_on_another_journal(tmp_path, monkeypatch, kind):
    monkeypatch.setattr(service, "_CLEANUP_UNCERTAIN", Event())

    def work(condition, cancel, charge, *, deadline):
        assert charge()
        if kind == "exception":
            raise RuntimeError("private")
        if kind == "bad_reply":
            return worker.Outcome("unknown")
        return worker.Outcome("succeeded", (96.0, 1.0), cleanup_confirmed=False)

    monkeypatch.setattr(worker, "run", work)
    a, b = journal(tmp_path, "one"), journal(tmp_path, "two")
    with service.supervise(*a) as owner:
        owner.submit(1, "dim")
        assert finished(owner) == store.Record(1, "dim", "unknown", 1)
        assert request(owner)[1]["state"] == "unknown"
    with service.supervise(*b) as other:
        if kind == "bad_reply":
            # The first journal is blocked, but its process cleanup was confirmed.
            assert request(other)[0] == 202
            assert finished(other).state == "unknown"
        else:
            assert request(other) == (503, {"error": "reconciliation_required"})
            assert not other.records()
            assert request(other, "GET", "/v1/probes", b"") == (200, {"records": []})


def test_demo_handles_process_contention_without_queue_or_retry(tmp_path, offline_api, monkeypatch):
    entered, release = Event(), Event()

    def held(condition, cancel, charge, *, deadline):
        entered.set()
        assert release.wait(5)
        return worker.Outcome("failed")

    with service.supervise(*journal(tmp_path, "other")) as other, monkeypatch.context() as patch:
        patch.setattr(worker, "run", held)
        other.submit(1, "dim")
        try:
            assert entered.wait(5)
            view = finish(client.CheckRun(tmp_path, client.Progress(), ("reference",)))
            assert view.blocked and view.problem == "busy" and view.attempting == "reference"
            assert not view.rows and not view.deliveries
            assert submissions(offline_api) == 1
        finally:
            release.set()
        assert finished(other).state == "failed"
    refreshed = finish(client.CheckRun(tmp_path, view))
    assert not refreshed.rows and not refreshed.blocked and submissions(offline_api) == 1
    final = finish(client.CheckRun(tmp_path, refreshed, ("reference",)))
    assert final.rows[0].slot == 1 and final.rows[0].state == "succeeded"
    assert submissions(offline_api) == 2


@pytest.mark.parametrize("bad", [{"extra": 1}, {"error": "invalid"}, {"inference_executed": True}])
def test_unrecognized_busy_reply_never_promises_no_reservation(
    tmp_path, offline_api, monkeypatch, bad
):
    call = api._call

    def reply(endpoint, method, path, body):
        if method == "POST":
            return 429, {"source": "synthetic", "inference_executed": False, "error": "busy", **bad}
        return call(endpoint, method, path, body)

    monkeypatch.setattr(api, "_call", reply)
    view = finish(client.CheckRun(tmp_path, client.Progress(), ("dim",)))
    assert view.blocked and view.problem == "unconfirmed" and view.attempting == "dim"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Objects required")
@pytest.mark.parametrize(
    "cut", ["prepare", "configure", "launch", "pipe", "commit", "resume", "reply"]
)
def test_worker_uses_the_same_deadline_at_every_transition(tmp_path, monkeypatch, cut):
    now = [0.0]
    clock = SimpleNamespace(monotonic=lambda: time.monotonic() + now[0])
    monkeypatch.setattr(worker, "time", clock)
    stages = {
        "configure": "configure",
        "launch": "launch_capture",
        "pipe": "write",
        "resume": "resume",
        "reply": "result",
    }
    observed = []

    def intercept(target, method, stage):
        original = getattr(target, method)

        def advance(*args):
            result = original(*args)
            if stage != "commit" or args[1].state == "dispatched":
                observed.append(stage)
                if cut == stage:
                    now[0] = 5.0
            return result

        monkeypatch.setattr(target, method, advance)

    intercept(worker, "pattern_png", "prepare")
    intercept(store._Store, "save", "commit")
    for stage, method in stages.items():
        intercept(worker._CaptureProcess, method, stage)
    pair = journal(tmp_path, "limited")
    with service.supervise(*pair) as owner:
        assert owner.submit(1, "dim").state == "reserved"
        charged = int(cut in ("commit", "resume", "reply"))
        assert finished(owner) == store.Record(1, "dim", "timed_out", charged)
        order = ["prepare", "configure", "launch", "pipe", "commit", "resume", "reply"]
        assert observed == order[: order.index(cut) + 1]
    with service.supervise(*pair) as fresh:
        assert request(fresh) == (200, store.Record(1, "dim", "timed_out", charged).public())


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Objects required")
def test_deadline_is_checked_under_the_dispatch_lock(tmp_path, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(
        worker, "time", SimpleNamespace(monotonic=lambda: time.monotonic() + now[0])
    )
    charge = service._Supervisor._charge

    def pause(owner, slot, deadline):
        now[0] = 5.0
        return charge(owner, slot, deadline)

    monkeypatch.setattr(service._Supervisor, "_charge", pause)
    with service.supervise(*journal(tmp_path, "late")) as owner:
        owner.submit(1, "dim")
        assert finished(owner) == store.Record(1, "dim", "timed_out")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Objects required")
def test_cleanup_failure_cannot_release_another_dispatch(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "_CLEANUP_UNCERTAIN", Event())
    checks = []
    cleanup = worker._CaptureProcess.cleanup

    def uncertain(*args):
        outcome = cleanup(*args)
        checks.append(outcome[:3])
        return (True, False, *outcome[2:])

    monkeypatch.setattr(worker._CaptureProcess, "cleanup", uncertain)
    with service.supervise(*journal(tmp_path, "first")) as owner:
        owner.submit(1, "dim")
        assert finished(owner) == store.Record(1, "dim", "unknown", 1)
    assert checks == [(True, True, True)]
    with service.supervise(*journal(tmp_path, "next")) as other:
        assert request(other) == (503, {"error": "reconciliation_required"}) and not other.records()


def test_refresh_of_other_journal_retains_rows_but_blocks_run_after_uncertain_cleanup(
    tmp_path, offline_api, monkeypatch
):
    view = finish(client.CheckRun(tmp_path, client.Progress(), ("reference",)))
    assert len(view.rows) == 1
    flag = Event()
    monkeypatch.setattr(service, "_CLEANUP_UNCERTAIN", flag)
    flag.set()
    again = finish(client.CheckRun(tmp_path, view))
    assert again.problem == "reconciliation_required" and again.blocked
    assert again.rows == view.rows and submissions(offline_api) == 1
