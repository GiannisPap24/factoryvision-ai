"""Streamlit comparison mode uses only a separate copy and fabricated synthetic records."""

from unittest.mock import Mock

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_client import offline_api as offline_api
from test_probe_verify_ui import _demo, _record, _text
from test_probe_verify_ui import site as site
from test_review_app import button

from factoryvision.app import probe_ui
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store


@pytest.fixture
def saved(site, monkeypatch, tmp_path_factory):
    folder = tmp_path_factory.mktemp("owner-retained")
    monkeypatch.setenv(audit.REFERENCE_ENVIRONMENT, str(folder))
    return folder / audit.FILENAME


def _check(site, saved, offline_api):
    at, *roots = site

    def original():
        return {
            p: (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for root in (*roots, saved.parent)
            for p in root.rglob("*")
        }

    before = original()
    assert not {"Capture diagnostics", "Verify history", "Refresh log", "Run checks"} & {
        b.label for b in at.button
    }
    button(at, "Compare history").click().run()
    assert before == original() and not offline_api and not at.exception
    assert probe_ui._JOB not in at.session_state
    message = _text(at)
    assert all(str(p) not in message for p in (*roots, saved.parent))
    return message


def test_comparison_is_explicit_and_independent_of_active_controls(
    site, saved, offline_api, monkeypatch
):
    at, _, _, external = site
    db, identity, seals = _record(site)
    saved.write_bytes((external / audit.FILENAME).read_bytes())
    denied = Mock(side_effect=AssertionError)
    monkeypatch.setattr(client, "CheckRun", denied)
    _demo(at)
    assert "Read-only review" in _text(at) and probe_ui._COMPARISON not in at.session_state
    msg = _check(site, saved, offline_api)
    assert "Exact match" in msg and "3 of 3 events" in msg and identity not in msg
    with store.open_store(db, identity, checkpoint=seals) as log:
        log.save(store.Record(2, "bright"))
        log.save(store.Record(2, "bright", "failed"))
    at.run()
    assert "Exact match" in _text(at)
    msg = _check(site, saved, offline_api)
    assert "History extends the copy" in msg and "3 of 5 events" in msg and "2 added later" in msg
    assert "Last request 02 · Bright light · Failed" in msg and not at.success
    button(at, "Overview").click().run()
    assert probe_ui._COMPARISON not in at.session_state
    denied.assert_not_called()


def test_mismatch_and_loss_remove_previous_counts(site, saved, offline_api):
    at, _, _, external = site
    _record(site)
    raw = (external / audit.FILENAME).read_bytes()
    saved.write_bytes(raw)
    _demo(at)
    assert "Exact match" in _check(site, saved, offline_api)
    saved.write_bytes(raw + raw[-audit._SIZE :])
    msg = _check(site, saved, offline_api)
    assert "does not match" in msg and "Do not retry" in msg and not at.success
    assert "Last verification" not in msg and "Covered by" not in msg
    saved.rename(saved.with_name("aside"))
    msg = _check(site, saved, offline_api)
    assert "Check the separate copy" in msg and "Last request" not in msg


def test_matching_copy_cannot_clear_a_pending_dispatch(site, saved, offline_api):
    at, _, _, external = site
    _record(site, "dispatched")
    saved.write_bytes((external / audit.FILENAME).read_bytes())
    _demo(at)
    msg = _check(site, saved, offline_api)
    assert not at.success and "Unresolved request" in msg and "Dispatch recorded" in msg
    assert "Do not retry" in msg and "2 of 2 events" in msg


def test_copy_mode_does_not_enroll_an_unused_workspace(site, saved, offline_api):
    at, root, _, external = site
    audit.prepare(external, root)
    _demo(at)
    msg = _check(site, saved, offline_api)
    assert "History not verified" in msg and "No history yet" not in msg
    assert not (root / client.DIRECTORY).exists() and not saved.exists()
