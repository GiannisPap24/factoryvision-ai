"""Exercise the Streamlit client via the real handler, SQLite and in-memory sockets."""

import json
import time
from contextlib import contextmanager
from dataclasses import replace
from threading import Event

import pytest
from test_probe_api import request

from factoryvision import probe_api as api
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_service, probe_store, probe_worker
from factoryvision.inference.capture_probe import CONDITIONS, measure_condition, measure_frame


def finish(job):
    until = time.monotonic() + 8
    while job.snapshot().busy and time.monotonic() < until:
        time.sleep(0.005)
    view = job.snapshot()
    assert not view.busy
    return view


@pytest.fixture
def offline_api(monkeypatch, tmp_path_factory):
    # Never consult or register a location in the operator's Windows profile.
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path_factory.mktemp("probe-profile")))
    events = []

    @contextmanager
    def serve(path, identity, **access):
        with probe_service.supervise(path, identity, **access) as owner:
            yield owner

    def send(owner, method, path, body):
        events.append((method, path))
        mime = "image/png" if "/frames/" in path else "application/json"
        code, result = request(owner, method, path, body or b"", mime=mime)
        return code, dict(result, source="synthetic", inference_executed=False)

    def measure(condition, cancel, charge, frame=None, *, deadline):
        if not charge():
            return probe_worker.Outcome("cancelled")
        readings = (
            measure_condition(condition) if frame is None else measure_frame(condition, frame)
        )
        return probe_worker.Outcome("succeeded", readings)

    monkeypatch.setattr(api, "serve", serve)
    monkeypatch.setattr(api, "_call", send)
    monkeypatch.setattr(probe_worker, "run", measure)
    return events


def submissions(events):
    return sum(
        method == "POST" and ("/frames/" in path or path == "/v1/probes") for method, path in events
    )


def test_persistent_session_reopen_and_stale_submission(tmp_path, offline_api):
    empty = finish(client.CheckRun(tmp_path))
    assert not (tmp_path / client.DIRECTORY).exists() and not offline_api
    view = finish(client.CheckRun(tmp_path, empty, CONDITIONS))
    assert len(view.rows) == 5 and view.current == view.rows and not view.problem
    assert [r.condition for r in view.rows] == list(CONDITIONS)
    assert [r.luma for r in view.rows] == [128, 96, 160, 128, 128]
    assert view.remaining == 59
    again = finish(client.CheckRun(tmp_path))
    assert again.rows == view.rows and not again.current
    last = finish(client.CheckRun(tmp_path, again, ("dim",)))
    assert last.current[0].slot == 6
    conflict = finish(client.CheckRun(tmp_path, view, ("reference",)))
    assert conflict.blocked and conflict.problem == "changed"
    assert finish(client.CheckRun(tmp_path, conflict)).rows == last.rows
    assert submissions(offline_api) == 6
    # A user-confirmed new run must not use a stale, empty view as authorization.
    assert finish(client.CheckRun(tmp_path, empty, ("bright",))).blocked
    assert submissions(offline_api) == 6


def test_lost_submit_response_requires_status_only(tmp_path, offline_api, monkeypatch):
    original = api._call

    def lost(*args):
        reply = original(*args)
        if args[1] == "POST":
            raise TimeoutError("private response with a sensitive value")
        return reply

    monkeypatch.setattr(api, "_call", lost)
    view = finish(client.CheckRun(tmp_path, client.Progress(), CONDITIONS))
    assert view.blocked and view.problem == "unconfirmed" and "private" not in repr(view)
    with pytest.raises(ValueError):
        client.CheckRun(tmp_path, view, CONDITIONS)
    reopened = finish(client.CheckRun(tmp_path, view))
    assert not reopened.blocked and len(reopened.rows) == 1
    assert submissions(offline_api) == 1


def test_one_cancel_during_measurement_and_no_later_submissions(tmp_path, offline_api, monkeypatch):
    running = Event()

    def held(condition, cancel, charge, frame, *, deadline):
        assert charge()
        running.set()
        assert cancel.wait(5)
        return probe_worker.Outcome("cancelled")

    monkeypatch.setattr(probe_worker, "run", held)
    job = client.CheckRun(tmp_path, client.Progress(), CONDITIONS)
    assert running.wait(5)
    job.cancel()
    job.cancel()
    assert job.cancelling
    view = finish(job)
    assert len(view.rows) == 1 and view.current[0].state == "cancelled" and not view.blocked
    assert offline_api.count(("POST", "/v1/probes/1/cancel")) == submissions(offline_api) == 1
    assert finish(client.CheckRun(tmp_path)).rows == view.rows


@pytest.mark.parametrize("outcome", ["timed_out", "failed", "unknown"])
def test_failed_sequence_stops_on_first_outcome(tmp_path, offline_api, monkeypatch, outcome):
    monkeypatch.setattr(probe_worker, "run", lambda *a, deadline: probe_worker.Outcome(outcome))
    view = finish(client.CheckRun(tmp_path, client.Progress(), CONDITIONS))
    assert len(view.rows) == 1 and view.rows[0].state == outcome
    assert view.blocked == (outcome == "unknown")
    assert submissions(offline_api) == 1


@pytest.mark.parametrize(
    "loss", ["directory", "owner.id", "checks.sqlite3", "checks.sqlite3-guard"]
)
def test_missing_log_does_not_authorize_replacement(tmp_path, offline_api, loss):
    view = finish(client.CheckRun(tmp_path, client.Progress(), ("reference",)))
    directory = tmp_path / client.DIRECTORY
    target = directory if loss == "directory" else directory / loss
    target.rename(tmp_path / "preserved")
    for plan in ((), ("dim",)):
        result = finish(client.CheckRun(tmp_path, view, plan))
        assert result.problem == "storage" and result.blocked
        assert not target.exists()
    assert submissions(offline_api) == 1


def test_stop_before_dispatch_and_reject_invalid_sequences(tmp_path, offline_api, monkeypatch):
    original = api._call
    entered, release = Event(), Event()

    def paused(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)

    monkeypatch.setattr(api, "_call", paused)
    job = client.CheckRun(tmp_path, client.Progress(), CONDITIONS)
    assert entered.wait(5)
    try:
        with pytest.raises(ValueError):
            client.CheckRun(tmp_path, job.snapshot(), CONDITIONS)
        job.cancel()
    finally:
        release.set()
    view = finish(job)
    assert view.problem == "stopped" and not submissions(offline_api)
    for plan in (("x",), ("dim", "dim"), CONDITIONS * 2, ("image",), ["dim"]):
        with pytest.raises(ValueError):
            client.CheckRun(tmp_path, view, plan)
    with pytest.raises(ValueError):
        client.CheckRun(tmp_path, None, CONDITIONS)
    full = replace(view, rows=(probe_store.Record(1, "dim", "failed"),) * 64)
    with pytest.raises(ValueError):
        client.CheckRun(tmp_path, full, ("dim",))


@pytest.mark.parametrize(
    "extra",
    [
        {"slot": True},
        {"condition": "bright"},
        {"state": "unknown"},
        {"dispatch_possible": 1},
        {"state": "dispatched", "luma_mean": 96.0},
        {"source": "real"},
        {"extra": "private"},
        {"inference_executed": True},
        {"state": "succeeded", "luma_mean": float("inf"), "edge_contrast_rms": 5.0},
    ],
)
def test_untrusted_or_unrelated_reply_is_not_displayed(extra, monkeypatch):
    row = probe_store.Record(1, "reference", "succeeded", 1, 128.0, 44.0).public()
    data = {**row, "source": "synthetic", "inference_executed": False, **extra}
    monkeypatch.setattr(api, "_call", lambda *a: (200, data))
    with pytest.raises((ValueError, probe_store.Unavailable)):
        client._step(None, 1, "reference", "status", None)


def test_thread_start_failure_sanitized(tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError("private")

    monkeypatch.setattr(client.Thread, "start", fail)
    view = finish(client.CheckRun(tmp_path))
    assert view.problem == "storage" and "private" not in repr(view)


def test_http_response_budget_and_connection_close(monkeypatch):
    payload = json.dumps(
        {
            "records": [
                probe_store.Record(i, "horizontal_motion", "succeeded", 1, 128.0, 23.94).public()
                for i in range(1, 65)
            ]
        }
    ).encode()
    closed = []

    class Mock:
        status = 200

        def __init__(self, host, port, timeout):
            assert host == "127.0.0.1" and port == 30000 and timeout == 4

        def request(self, method, path, body, headers):
            assert headers["Authorization"] == "Bearer test"

        def getresponse(self):
            return self

        def getheader(self, key):
            return str(len(payload))

        def read(self, limit):
            return payload[:limit]

        def close(self):
            closed.append(True)

    monkeypatch.setattr(api, "HTTPConnection", Mock)
    endpoint = api.Endpoint(30000, "test")
    assert len(api._call(endpoint, "GET", "/v1/probes")[1]["records"]) == 64
    with pytest.raises(ValueError):
        api._call(endpoint, "GET", "/v1/probes/1")
    payload = b"x" * 16385
    with pytest.raises(ValueError):
        api._call(endpoint, "GET", "/v1/probes")
    assert len(closed) == 3
