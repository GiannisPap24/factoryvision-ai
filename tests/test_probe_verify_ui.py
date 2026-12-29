"""Read-only history checks in Demo. Only temporary synthetic records and profiles."""

from threading import Event

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_client import offline_api as offline_api
from test_probe_client import submissions
from test_probe_ui import board, settle
from test_review_app import button

from factoryvision import probe_api
from factoryvision.app import probe_ui
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker


@pytest.fixture
def site(source_app, offline_api, tmp_path_factory, monkeypatch):
    at, engine = source_app
    profile = tmp_path_factory.mktemp("profile")
    external = tmp_path_factory.mktemp("independent")
    monkeypatch.setattr(store, "_observed", {})
    monkeypatch.setenv("USERPROFILE", str(profile))
    monkeypatch.setenv("LOCALAPPDATA", str(profile))
    monkeypatch.setenv(audit.ENVIRONMENT, str(external))
    return at, engine.root, profile, external


def _demo(at):
    at.run()
    button(at, "Open synthetic demo").click().run()
    assert not at.exception and probe_ui._VERIFICATION not in at.session_state


def _text(at):
    return " ".join(
        x.value for group in (at.caption, at.info, at.success, at.warning, at.error) for x in group
    )


def _verify(site, calls):
    at, *roots = site

    def snapshot():
        return {
            p: (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for root in roots
            for p in root.rglob("*")
        }

    before = snapshot(), store._observed.copy(), calls.copy()
    job = at.session_state.get(probe_ui._JOB)
    view = job.snapshot() if job else None
    assert not button(at, "Verify history").disabled
    button(at, "Verify history").click().run()
    assert not at.exception
    assert before == (snapshot(), store._observed, calls)
    if job is not None:
        assert at.session_state[probe_ui._JOB] is job and job.snapshot() is view
    else:
        assert probe_ui._JOB not in at.session_state
    message = _text(at)
    assert all(str(p) not in message for p in roots)
    return message


def _record(site, state="succeeded", charged=1):
    _, root, _, external = site
    audit.prepare(external, root)
    db, identity, seals = client._journal(root, None, create=True, audit_dir=external)
    with store.open_store(db, identity, checkpoint=seals) as log:
        log.save(store.Record(1, "dim"))
        if charged:
            log.save(store.Record(1, "dim", "dispatched", 1))
        if state not in ("reserved", "dispatched"):
            values = (96.125, 44.625) if state == "succeeded" else ()
            log.save(store.Record(1, "dim", state, charged, *values))
    return db, identity, seals


def test_local_only_does_not_offer_verification(site, monkeypatch):
    at, root, _, _ = site
    monkeypatch.delenv(audit.ENVIRONMENT)
    _demo(at)
    assert button(at, "Verify history").disabled and "requires independent logging" in _text(at)
    button(at, "Capture diagnostics").click().run()
    assert not settle(at).blocked
    assert button(at, "Verify history").disabled and not button(at, "Run checks").disabled
    assert not (root / client.DIRECTORY).exists()


def test_no_implicit_enrollment_or_execution(site, offline_api):
    at, root, _, external = site
    _demo(at)
    assert "original independent storage" in _verify(site, offline_api)
    assert button(at, "Capture diagnostics").disabled
    audit.prepare(external, root)
    assert "No history yet" in _verify(site, offline_api)
    button(at, "Capture diagnostics").click().run()
    assert not settle(at).blocked and probe_ui._VERIFICATION not in at.session_state
    assert "No history yet" in _verify(site, offline_api)
    assert not (root / client.DIRECTORY).exists() and not offline_api
    button(at, "Run checks").click().run()
    assert len(settle(at).rows) == 5 and probe_ui._VERIFICATION not in at.session_state
    assert "5 requests · 15 events" in _verify(site, offline_api)
    assert at.get("download_button") and submissions(offline_api) == 5
    button(at, "Back to demo").click().run()
    assert probe_ui._VERIFICATION not in at.session_state
    assert "History consistent" in _verify(site, offline_api)
    button(at, "Overview").click().run()
    assert probe_ui._VERIFICATION not in at.session_state


@pytest.mark.parametrize(
    "state,charged",
    [("reserved", 0), ("dispatched", 1), ("cancelling", 1), ("unknown", 1), ("interrupted", 0)],
)
def test_verify_before_opening_preserves_unresolved_slot(site, offline_api, state, charged):
    at, *_ = site
    _record(site, state, charged)
    _demo(at)
    message = _verify(site, offline_api)
    assert "Unresolved request" in message and "Do not retry" in message
    assert ("worker may have started" if charged else "No dispatch was recorded") in message
    assert "Last request 01 · Dim light" in message and "History consistent" not in message
    assert at.session_state[probe_ui._VERIFICATION].last_event["intended_state"] == state
    assert not offline_api
    # Only the subsequent explicit open may record an interruption.
    button(at, "Capture diagnostics").click().run()
    assert settle(at).blocked
    assert "Unresolved request" in _verify(site, offline_api)
    assert button(at, "Run checks").disabled and submissions(offline_api) == 0


@pytest.mark.parametrize(
    "state,label",
    [
        ("succeeded", "Measured"),
        ("failed", "Failed"),
        ("timed_out", "Timed out"),
        ("cancelled", "Cancelled"),
    ],
)
def test_match_reports_recorded_outcome_only(site, offline_api, state, label):
    at, *_ = site
    _, identity, _ = _record(site, state)
    _demo(at)
    message = _verify(site, offline_api)
    assert "History consistent" in message and "1 request · 3 events" in message
    assert f"Last request 01 · Dim light · {label}" in message
    assert identity not in message and "96.125" not in message and "44.625" not in message
    assert not offline_api


def test_missing_log_and_reconnect_never_clear_a_block(site, offline_api):
    at, _, _, external = site
    _record(site)
    _demo(at)
    button(at, "Capture diagnostics").click().run()
    assert not settle(at).blocked
    original = external / audit.FILENAME
    saved = original.rename(external / "aside")
    message = _verify(site, offline_api)
    assert "History not verified" in message and "Verified against" not in message
    assert "Last verification" not in message and button(at, "Run checks").disabled
    button(at, "Refresh log").click().run()
    assert settle(at).blocked and probe_ui._VERIFICATION not in at.session_state
    saved.rename(original)
    assert "Existing restrictions still apply" in _verify(site, offline_api)
    assert "check access again" in _text(at) and not at.error
    assert button(at, "Run checks").disabled
    button(at, "Refresh log").click().run()
    assert not settle(at).blocked and submissions(offline_api) == 0


def test_failed_verification_separates_old_readings_from_active_results(site, offline_api):
    at, root, _, external = site
    audit.prepare(external, root)
    _demo(at)
    button(at, "Capture diagnostics").click().run()
    settle(at)
    button(at, "Run checks").click().run()
    assert len(settle(at).rows) == 5 and at.get("download_button")
    with client._CAPACITY:
        message = _verify(site, offline_api)
    assert "Previously loaded" in message and not at.success
    assert not at.get("download_button") and button(at, "Run checks").disabled
    assert " ms" not in board(at)
    assert "59 of 64 slots left" in _verify(site, offline_api)
    assert at.get("download_button") and submissions(offline_api) == 5


def test_sidecar_busy_and_local_damage_are_distinct(site, offline_api):
    at, *_ = site
    db, _, seals = _record(site)
    _demo(at)
    with client._CAPACITY:
        assert "other session" in _verify(site, offline_api)
    extra = db.with_name(db.name + "-journal")
    extra.write_bytes(b"retain")
    assert "SQLite files together" in _verify(site, offline_api)
    extra.rename(extra.with_name("aside"))
    seals.profile.write_bytes(b"invalid")
    message = _verify(site, offline_api)
    assert "owner review" in message and "Last request" not in message
    assert not offline_api


def test_new_slot_does_not_refresh_loaded_readings(site, offline_api):
    at, *_ = site
    db, identity, seals = _record(site)
    _demo(at)
    button(at, "Capture diagnostics").click().run()
    assert len(settle(at).rows) == 1
    with store.open_store(db, identity, checkpoint=seals) as log:
        log.save(store.Record(2, "bright"))
        log.save(store.Record(2, "bright", "cancelled"))
    message = _verify(site, offline_api)
    assert "out of date" in message and "2 requests" in message
    assert button(at, "Run checks").disabled
    at.run()
    assert button(at, "Run checks").disabled
    button(at, "Refresh log").click().run()
    assert len(settle(at).rows) == 2 and "Last verification" not in _text(at)
    assert not button(at, "Run checks").disabled and submissions(offline_api) == 0


def test_empty_enrolled_log_has_no_implied_result(site, offline_api):
    at, root, _, external = site
    audit.prepare(external, root)
    client._journal(root, None, create=True, audit_dir=external)
    _demo(at)
    message = _verify(site, offline_api)
    assert "0 requests · 0 events" in message and "Last request" not in message
    assert "History consistent" in message and not offline_api


def test_match_after_lost_reply_does_not_claim_session_ownership(site, offline_api, monkeypatch):
    at, root, _, external = site
    audit.prepare(external, root)
    _demo(at)
    button(at, "Capture diagnostics").click().run()
    settle(at)
    original = probe_api._call

    def drop(*args):
        reply = original(*args)
        if args[1:3] == ("GET", "/v1/probes/1"):
            raise TimeoutError("private-response")
        return reply

    monkeypatch.setattr(probe_api, "_call", drop)
    button(at, "Run checks").click().run()
    view = settle(at)
    assert view.blocked and view.review and not view.recovered
    message = _verify(site, offline_api)
    assert "Existing restrictions still apply" in message and "private-response" not in message
    assert "Unconfirmed" in board(at) and button(at, "Run checks").disabled
    assert not at.get("download_button") and submissions(offline_api) == 1


def test_verification_disabled_during_sequence(site, offline_api, monkeypatch):
    at, root, _, external = site
    audit.prepare(external, root)
    entered = Event()

    def hold(condition, cancel, charge, frame, *, deadline):
        assert charge()
        entered.set()
        assert cancel.wait(6)
        return probe_worker.Outcome("cancelled")

    monkeypatch.setattr(probe_worker, "run", hold)
    _demo(at)
    button(at, "Capture diagnostics").click().run()
    settle(at)
    button(at, "Run checks").click().run()
    assert entered.wait(4) and button(at, "Verify history").disabled
    button(at, "Cancel checks").click().run()
    assert settle(at).rows[0].state == "cancelled"
    assert "Cancelled" in _verify(site, offline_api) and submissions(offline_api) == 1
