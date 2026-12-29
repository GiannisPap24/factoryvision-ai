"""Demo controls under Streamlit, with the offline synthetic API fixture only."""

from threading import Event

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api
from test_review_app import button

from factoryvision import probe_api
from factoryvision.app import probe_ui
from factoryvision.inference import (
    inspection_history,
    probe_client,
    probe_service,
    probe_store,
    probe_worker,
)


def settle(at):
    assert not at.exception
    view = finish(at.session_state[probe_ui._JOB])
    at.run()
    assert not at.exception
    return view


def enter(at):
    at.run()
    button(at, "Open synthetic demo").click().run()
    button(at, "Capture diagnostics").click().run()
    return settle(at)


def board(at):
    return next(x.proto.body for x in at.get("html") if 'class="fv-checks"' in x.proto.body)


def comparisons(at):
    return [t.value for t in at.table if "Δ Luma" in t.value.columns]


def test_open_run_refresh_back_and_return(source_app, offline_api, tmp_path):
    at, _ = source_app
    source = enter(at)
    assert not source.rows and not (tmp_path / probe_client.DIRECTORY).exists()
    assert not at.file_uploader and not at.camera_input
    assert board(at).count(">Ready<") == 5 and "Request 01" not in board(at)
    button(at, "Run checks").click().run()
    first = settle(at)
    assert not at.error and len(first.rows) == 5
    assert board(at).count(">Measured<") == 5 and "44.63" in board(at)
    assert any("5 of 5 measured" in message.value for message in at.success)
    assert not (tmp_path / inspection_history.FILE).exists()
    assert "synthetic_demo" not in at.session_state
    assert [b.label for b in at.get("download_button")] == ["Download timing JSON"]
    assert len(first.deliveries) == 5 and " ms" in board(at)
    (table,) = comparisons(at)
    assert list(table["Δ Luma"]) == ["+0.00", "-32.00", "+32.00", "+0.00", "+0.00"]
    assert list(table["Δ Edge RMS"])[:4] == ["+0.00"] * 3 + ["-33.65"]
    assert list(table["Pattern"]) == [
        "Reference",
        "Dim light",
        "Bright light",
        "Defocus",
        "Horizontal motion",
    ]
    assert any("5 of 5 replies" in c.value for c in at.caption)
    at.selectbox("fv_preview_pattern").set_value("defocus").run()
    assert any("Total observed" in x.proto.body for x in at.get("html"))
    assert submissions(offline_api) == 5
    at.selectbox("fv_probe_selection").set_value("defocus").run()
    button(at, "Run checks").click().run()
    updated = settle(at)
    assert len(updated.rows) == 6 and updated.current[0].condition == "defocus"
    assert not comparisons(at)
    assert "Request 06" in board(at) and "10.98" in board(at)
    button(at, "Refresh log").click().run()
    assert settle(at).rows == updated.rows
    assert not comparisons(at)
    assert not at.get("download_button") and " ms" not in board(at)
    assert submissions(offline_api) == 6
    button(at, "Back to demo").click().run()
    assert not at.exception and probe_ui._JOB not in at.session_state
    button(at, "Generate synthetic demo").click().run()
    assert len(at.get("download_button")) == 4
    button(at, "Clear synthetic demo").click().run()
    button(at, "Capture diagnostics").click().run()
    assert settle(at).rows == updated.rows and submissions(offline_api) == 6


def test_sequence_never_borrows_a_prior_measurement(source_app, offline_api, monkeypatch):
    at, _ = source_app
    enter(at)
    button(at, "Run checks").click().run()
    settle(at)
    original = probe_worker.run

    def fail_dim(condition, *args, deadline):
        if condition == "dim":
            return probe_worker.Outcome("failed")
        return original(condition, *args, deadline=deadline)

    monkeypatch.setattr(probe_worker, "run", fail_dim)
    button(at, "Run checks").click().run()
    latest = settle(at)
    assert len(latest.current) == 2
    (table,) = comparisons(at)
    assert list(table["Pattern"])[:2] == ["Reference", "Dim light · Failed"]
    assert all(v.endswith(" · Not submitted") for v in table["Pattern"][2:])
    assert list(table["Δ Luma"]) == list(table["Δ Edge RMS"]) == ["+0.00"] + ["—"] * 4
    assert list(table["Time (ms)"])[2:] == ["—"] * 3
    assert any("2 of 5 replies" in c.value for c in at.caption)
    assert len(at.get("download_button")) == 1
    job = at.session_state[probe_ui._JOB]
    job._update(deliveries=latest.deliveries[:1])
    at.run()
    assert not at.exception and not comparisons(at) and not at.get("download_button")
    assert any("timing records do not match" in w.value for w in at.warning)
    assert " ms" not in board(at)
    assert submissions(offline_api) == 7


@pytest.mark.parametrize("exit_action", ["cancel", "navigate", "category"])
def test_cancel_in_place_or_leave_stops_pending_work(
    source_app, offline_api, monkeypatch, exit_action
):
    at, _ = source_app
    entered = Event()

    def hold(condition, cancel, charge, frame, *, deadline):
        assert charge()
        entered.set()
        assert cancel.wait(6)
        return probe_worker.Outcome("cancelled")

    monkeypatch.setattr(probe_worker, "run", hold)
    enter(at)
    button(at, "Run checks").click().run()
    job = at.session_state[probe_ui._JOB]
    assert entered.wait(4)
    assert not button(at, "Cancel checks").disabled and button(at, "Refresh log").disabled
    if exit_action == "cancel":
        button(at, "Cancel checks").click().run()
        settle(at)
        assert ">Cancelled<" in board(at) and board(at).count(">Not submitted<") == 4
    elif exit_action == "navigate":
        button(at, "Overview").click().run()
    else:
        at.selectbox[0].set_value("MetalParts (experimental)").run()
    assert not at.exception
    if exit_action != "cancel":
        assert probe_ui._JOB not in at.session_state
    assert finish(job).rows[0].state == "cancelled"
    assert submissions(offline_api) == 1


@pytest.mark.parametrize(
    "lost", [("POST", "/v1/probes/1/frames/reference"), ("GET", "/v1/probes/1")]
)
def test_response_lost_after_commit_is_not_shown_as_unsent(
    source_app, offline_api, monkeypatch, lost
):
    at, _ = source_app
    enter(at)
    original = probe_api._call

    def drop(*args):
        reply = original(*args)
        if args[1:3] == lost:
            raise TimeoutError("private-path-credential")
        return reply

    monkeypatch.setattr(probe_api, "_call", drop)
    button(at, "Run checks").click().run()
    view = settle(at)
    assert view.blocked and button(at, "Run checks").disabled
    assert board(at).count(">Unconfirmed<") == 1 and board(at).count(">Not submitted<") == 4
    assert any("Last known log" in x.value for x in at.caption)
    assert all("private-path" not in msg.value for msg in at.error)
    button(at, "Refresh log").click().run()
    reopened = settle(at)
    assert len(reopened.rows) == 1 and submissions(offline_api) == 1
    assert not at.error and not button(at, "Run checks").disabled


def test_uncertain_worker_blocks_new_submissions(source_app, offline_api, monkeypatch):
    at, _ = source_app
    monkeypatch.setattr(probe_worker, "run", lambda *a, deadline: probe_worker.Outcome("unknown"))
    enter(at)
    button(at, "Run checks").click().run()
    assert settle(at).blocked
    assert any("uncertain outcome" in msg.value for msg in at.error)
    button(at, "Refresh log").click().run()
    assert settle(at).blocked and button(at, "Run checks").disabled
    assert submissions(offline_api) == 1


@pytest.mark.parametrize(
    "code,reason,label", [(429, "busy", "Busy"), (503, "reconciliation_required", "Blocked")]
)
def test_refused_submission_is_distinct_from_unsent_and_lost(
    source_app, offline_api, monkeypatch, code, reason, label
):
    at, _ = source_app
    enter(at)
    original = probe_api._call
    refusals = []

    def refuse_second(endpoint, method, path, body):
        if method == "POST" and path.endswith("/2/frames/dim"):
            refusals.append(path)
            return code, {"source": "synthetic", "inference_executed": False, "error": reason}
        return original(endpoint, method, path, body)

    monkeypatch.setattr(probe_api, "_call", refuse_second)
    button(at, "Run checks").click().run()
    view = settle(at)
    assert view.blocked and view.problem == reason and view.attempting == "dim"
    assert len(view.rows) == 1 and view.rows[0].state == "succeeded"
    assert board(at).count(">Measured<") == 1 and board(at).count(f">{label}<") == 1
    assert board(at).count(">Not submitted<") == 3 and ">Unconfirmed<" not in board(at)
    assert not comparisons(at) and not at.get("download_button")
    assert button(at, "Run checks").disabled
    assert any(
        ("No new check was queued" if code == 429 else "Do not retry") in m.value for m in at.error
    )
    button(at, "Refresh log").click().run()
    assert settle(at).rows == view.rows and len(refusals) == 1
    assert submissions(offline_api) == 1


def test_unconfirmed_cleanup_blocks_other_sessions_before_storage(
    source_app, offline_api, monkeypatch, tmp_path
):
    at, _ = source_app
    flag = Event()
    monkeypatch.setattr(probe_service, "_CLEANUP_UNCERTAIN", flag)
    enter(at)
    flag.set()
    button(at, "Run checks").click().run()
    assert settle(at).problem == "reconciliation_required"
    button(at, "Refresh log").click().run()
    assert settle(at).blocked and button(at, "Run checks").disabled
    assert not offline_api and not (tmp_path / probe_client.DIRECTORY).exists()
    assert any("previous worker stopped" in m.value for m in at.error)


def test_recovery_after_missing_folder_never_resubmits(source_app, offline_api, tmp_path):
    at, _ = source_app
    enter(at)
    assert not (tmp_path / probe_client.CHECKPOINT).parent.exists()
    button(at, "Run checks").click().run()
    first = settle(at)
    assert any("Workspace and Windows profile checks passed" in c.value for c in at.caption)
    button(at, "Back to demo").click().run()
    directory = tmp_path / probe_client.DIRECTORY
    original = directory.rename(tmp_path / "preserved")
    button(at, "Capture diagnostics").click().run()
    assert settle(at).blocked and button(at, "Run checks").disabled
    assert board(at).count(">Blocked<") == 5
    assert any("could not be verified" in error.value for error in at.error)
    assert any(e.label == "Storage and recovery" for e in at.expander)
    assert not directory.exists()
    original.rename(directory)
    button(at, "Refresh log").click().run()
    assert settle(at).rows == first.rows and submissions(offline_api) == 5
    assert not button(at, "Run checks").disabled and not at.error


def test_legacy_log_is_labelled_and_never_resumed(source_app, offline_api, tmp_path):
    at, _ = source_app
    directory = tmp_path / probe_client.DIRECTORY
    directory.mkdir(parents=True)
    path = directory / "checks.sqlite3"
    identity = probe_store.initialize(path)
    (directory / "owner.id").write_text(identity, encoding="ascii")
    with probe_store.open_store(path, identity) as log:
        log.save(probe_store.Record(1, "dim"))
    assert enter(at).problem == "legacy"
    assert button(at, "Run checks").disabled and "Unconfirmed" in board(at)
    assert any("earlier log is read-only" in error.value for error in at.error)
    assert not offline_api
    with probe_store.open_store(path, identity) as log:
        assert log.records[1].state == "reserved"


def test_final_slot_and_exhaustion(source_app, offline_api, tmp_path):
    at, _ = source_app
    path, identity, seal = probe_client._journal(tmp_path, None, create=True)
    with probe_store.open_store(path, identity, checkpoint=seal) as log:
        for i in range(1, 64):
            log.save(probe_store.Record(i, "dim"))
            log.save(probe_store.Record(i, "dim", "failed"))
    assert enter(at).remaining == 1 and button(at, "Run checks").disabled
    at.selectbox("fv_probe_selection").set_value("dim").run()
    button(at, "Run checks").click().run()
    assert settle(at).remaining == 0 and button(at, "Run checks").disabled
    assert any("All 64" in msg.value for msg in at.warning)
    button(at, "Refresh log").click().run()
    assert settle(at).remaining == 0 and submissions(offline_api) == 1
