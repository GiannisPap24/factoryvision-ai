"""Only an original owner's evidence can link a lost reply to a refreshed slot."""

from threading import Event

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api
from test_probe_recovery import files, reopen, run
from test_probe_ui import board, enter, settle
from test_review_app import button

from factoryvision import probe_api
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker as worker
from factoryvision.inference.capture_probe import CONDITIONS


def refresh(root, before):
    return finish(client.CheckRun(root, before))


def drop_reply(monkeypatch, path, *, before=False, no_status=False):
    call = probe_api._call

    def send(endpoint, method, uri, data):
        if (before and uri == path) or (no_status and method == "GET" and uri != "/v1/probes"):
            raise TimeoutError("private error")
        result = call(endpoint, method, uri, data)
        if uri == path:
            raise TimeoutError("private error")
        return result

    monkeypatch.setattr(probe_api, "_call", send)


@pytest.mark.parametrize("later", [None, "dim", "bright"])
def test_no_reservation_never_borrows_a_later_slot(tmp_path, offline_api, monkeypatch, later):
    with monkeypatch.context() as patch:
        drop_reply(patch, "/v1/probes/1/frames/dim", before=True)
        lost = run(tmp_path)
    assert lost.blocked and not lost.rows
    assert submissions(offline_api) == 0
    if later:
        other = run(tmp_path, reopen(tmp_path), later)
        assert other.current[0].condition == later and not other.blocked
    n = len(offline_api)
    view = refresh(tmp_path, lost)
    assert view.blocked and not view.recovered
    assert view.review.slot == 1 and view.review.condition == "dim"
    assert refresh(tmp_path, view).blocked
    with pytest.raises(ValueError):
        run(tmp_path, view)
    assert offline_api[n:] == [("GET", "/v1/probes")] * 2


def test_lost_reply_and_status_cannot_be_attributed_by_pattern(tmp_path, offline_api, monkeypatch):
    with monkeypatch.context() as patch:
        drop_reply(patch, "/v1/probes/1/frames/dim", no_status=True)
        lost = run(tmp_path)
    assert lost.blocked and lost.review.observed is None
    assert "private" not in repr(lost)
    checked = refresh(tmp_path, lost)
    assert checked.rows and checked.rows[0].condition == "dim"
    assert checked.blocked and not checked.recovered and submissions(offline_api) == 1


def test_exact_slot_survives_busy_and_storage_failure(tmp_path, offline_api, monkeypatch):
    with monkeypatch.context() as patch:
        drop_reply(patch, "/v1/probes/2/frames/dim")
        lost = finish(client.CheckRun(tmp_path, client.Progress(), CONDITIONS))
    assert lost.review.observed and lost.review.slot == 2 and len(lost.rows) == 1
    assert submissions(offline_api) == 2
    with client._CAPACITY:
        busy = refresh(tmp_path, lost)
    assert busy.problem == "busy" and busy.review == lost.review and not busy.recovered
    seal = files(tmp_path)[-1]
    moved = seal.rename(tmp_path / "original")
    broken = refresh(tmp_path, busy)
    assert broken.problem == "storage" and not broken.recovered and broken.review == lost.review
    moved.rename(seal)
    extra = run(tmp_path, reopen(tmp_path), "dim")
    saved = {p: p.read_bytes() for p in files(tmp_path)}
    n = len(offline_api)
    checked = refresh(tmp_path, broken)
    assert checked.recovered == extra.rows[1] and checked.recovered.slot == 2
    assert not checked.current and not checked.deliveries and not checked.blocked
    assert refresh(tmp_path, checked).recovered == checked.recovered
    assert offline_api[n:] == [("GET", "/v1/probes")] * 2
    assert saved == {p: p.read_bytes() for p in saved}
    new = run(tmp_path, checked, "bright")
    assert new.review is None and new.current[0].slot == 4


def test_cancel_reply_lost_keeps_dispatch_and_never_resumes(tmp_path, offline_api, monkeypatch):
    running = Event()

    def hold(condition, cancel, charge, frame, *, deadline):
        assert charge()
        running.set()
        assert cancel.wait(6)
        return worker.Outcome("cancelled")

    monkeypatch.setattr(worker, "run", hold)
    drop_reply(monkeypatch, "/v1/probes/1/cancel")
    job = client.CheckRun(tmp_path, client.Progress(), CONDITIONS)
    assert running.wait(5)
    job.cancel()
    lost = finish(job)
    assert lost.blocked and lost.review.observed.state in store.ACTIVE
    checked = refresh(tmp_path, lost)
    assert checked.recovered == store.Record(1, "reference", "cancelled", 1)
    assert not checked.blocked and not checked.current
    assert offline_api.count(("POST", "/v1/probes/1/cancel")) == submissions(offline_api) == 1


@pytest.mark.parametrize("path", ["/v1/probes/2/frames/dim", "/v1/probes/2"])
def test_operator_sees_original_slot_after_manual_refresh(
    source_app, offline_api, monkeypatch, path
):
    app, _ = source_app
    enter(app)
    with monkeypatch.context() as patch:
        drop_reply(patch, path)
        button(app, "Run checks").click().run()
        lost = settle(app)
    assert lost.blocked and button(app, "Run checks").disabled
    assert any("Original request 02 · Dim light" in t.value for t in app.markdown)
    assert board(app).count(">Not submitted<") == 3
    assert "private error" not in repr(lost) and not app.get("download_button")
    button(app, "Refresh log").click().run()
    found = settle(app)
    assert found.recovered == found.rows[1] and not found.blocked
    assert not app.get("download_button") and not button(app, "Run checks").disabled
    assert any("Log verified · Request 02 · Dim light" in t.value for t in app.info)
    assert submissions(offline_api) == 2


@pytest.mark.parametrize(
    "other,explanation",
    [(None, "no entry"), ("dim", "different condition"), ("reference", "matching slot")],
)
def test_unlinked_results_have_no_reading_or_retry(
    source_app, offline_api, monkeypatch, other, explanation
):
    app, engine = source_app
    enter(app)
    with monkeypatch.context() as patch:
        drop_reply(patch, "/v1/probes/1/frames/reference", before=True)
        button(app, "Run checks").click().run()
        assert settle(app).blocked
    if other:
        other_view = run(engine.root, reopen(engine.root), other)
        assert other_view.current[0].condition == other and not other_view.blocked
    button(app, "Refresh log").click().run()
    view = settle(app)
    assert view.blocked and button(app, "Run checks").disabled
    assert "Unconfirmed" in board(app) and "128.00" not in board(app)
    assert any(explanation in t.value for t in app.markdown)
    assert not app.get("download_button") and not app.success
    assert submissions(offline_api) == int(bool(other))


@pytest.mark.parametrize(
    "state,charged",
    [("reserved", 0), ("dispatched", 1), ("cancelling", 1), ("unknown", 0), ("unknown", 1)],
)
def test_operator_reviews_interruption_without_dispatch(source_app, offline_api, state, charged):
    app, engine = source_app
    path, identity, seals = client._journal(engine.root, None, create=True)
    with store.open_store(path, identity, checkpoint=seals) as log:
        log.save(store.Record(1, "bright"))
        if charged:
            log.save(store.Record(1, "bright", "dispatched", 1))
        if state in ("unknown", "cancelling"):
            log.save(store.Record(1, "bright", state, charged))
    view = enter(app)
    assert view.blocked and view.rows[0].state in store.UNCERTAIN
    label = "Unconfirmed" if state == "unknown" else "Interrupted"
    assert any(f"Request 01 · Bright light · {label}" in t.value for t in app.markdown)
    hint = "may have started" if charged else "No dispatch was recorded"
    assert any(hint in t.value for t in app.markdown)
    assert not app.get("download_button") and button(app, "Run checks").disabled
    button(app, "Refresh log").click().run()
    assert settle(app).rows == view.rows
    assert offline_api == [("GET", "/v1/probes")] * 2


@pytest.mark.parametrize(
    "observed,refreshed",
    [
        (store.Record(1, "dim"), ()),
        (store.Record(1, "dim"), (store.Record(1, "bright", "failed"),)),
        (store.Record(1, "dim", "dispatched", 1), (store.Record(1, "dim", "cancelled"),)),
        (store.Record(1, "dim", "cancelling", 1), (store.Record(1, "dim", "failed", 1),)),
        (store.Record(1, "dim", "cancelled"), (store.Record(1, "dim", "failed"),)),
    ],
)
def test_inconsistent_status_cannot_replace_the_original_observation(
    tmp_path, offline_api, monkeypatch, observed, refreshed
):
    _, identity, _ = client._journal(tmp_path, None, create=True)
    lost = client.Progress(
        identity=identity, review=client.Review(1, "dim", observed), problem="unconfirmed"
    )
    monkeypatch.setattr(client, "_records", lambda endpoint: refreshed)
    checked = refresh(tmp_path, lost)
    assert checked.problem == "storage" and checked.blocked and not checked.recovered
    assert checked.review == lost.review and not checked.rows and not offline_api


def test_recovered_readings_refer_to_original_slot(source_app, offline_api, monkeypatch):
    app, engine = source_app
    enter(app)
    send = probe_api._call

    def lose_final(owner, method, uri, data):
        result = send(owner, method, uri, data)
        if uri == "/v1/probes/1" and result[0] == 200:
            raise TimeoutError
        return result

    with monkeypatch.context() as patch:
        patch.setattr(probe_api, "_call", lose_final)
        button(app, "Run checks").click().run()
        assert settle(app).blocked
    later = run(engine.root, reopen(engine.root), "reference")
    assert later.current[0].slot == 2
    button(app, "Refresh log").click().run()
    found = settle(app)
    assert found.recovered.slot == 1 and "Request 02" in board(app)
    assert any("Request 01" in t.value and "Mean luma 128.00" in t.value for t in app.info)
    assert submissions(offline_api) == 2


def test_lost_reply_for_uncertain_outcome_remains_blocked(source_app, offline_api, monkeypatch):
    app, _ = source_app
    enter(app)
    monkeypatch.setattr(worker, "run", lambda *a, **k: worker.Outcome("unknown"))
    drop_reply(monkeypatch, "/v1/probes/1/frames/reference")
    button(app, "Run checks").click().run()
    assert settle(app).blocked
    button(app, "Refresh log").click().run()
    view = settle(app)
    assert view.blocked and view.rows[0].state == "unknown"
    assert not app.info and not app.get("download_button")
    assert any("No dispatch was recorded" in t.value for t in app.markdown)
    assert button(app, "Run checks").disabled and submissions(offline_api) == 1
