"""An external synthetic event log survives a joint workspace and profile rollback."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_api import request
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api
from test_probe_ui import enter, settle
from test_review_app import button

from factoryvision import probe_api
from factoryvision import probe_audit as cli
from factoryvision.inference import probe_audit as events
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store


@pytest.fixture(autouse=True)
def independent_process_state(monkeypatch):
    # Unrelated disposable sites must not consume the next test's 128-location budget.
    # All reopens in a single scenario still share the same process-local evidence.
    monkeypatch.setattr(store, "_observed", {})


@pytest.fixture
def locations(tmp_path, monkeypatch, offline_api):
    work, profile, audit = (tmp_path / name for name in ("work", "profile", "external"))
    for folder in (work, profile, audit):
        folder.mkdir()
    monkeypatch.setenv("USERPROFILE", str(profile))
    monkeypatch.setenv("LOCALAPPDATA", str(profile))
    return work, profile, audit


def test_audit_admission_requires_explicit_preparation(locations):
    work, profile, audit = locations
    view = finish(client.CheckRun(work, audit_dir=audit))
    assert view.blocked and view.problem == "audit"
    assert not list(work.iterdir()) and not list(profile.iterdir()) and not list(audit.iterdir())


def check(work, directory, previous=None, condition=None):
    plan = (condition,) if condition else ()
    return finish(client.CheckRun(work, previous, plan, audit_dir=directory))


def enroll(locations):
    work, _, audit = locations
    events.prepare(audit, work)
    prepared = check(work, audit)
    assert prepared.audit_enabled and not prepared.blocked and not prepared.rows
    view = check(work, audit, prepared, "dim")
    assert not view.blocked and view.rows[0].luma == 96
    return view


def snapshot(*roots):
    return {p: p.read_bytes() for root in roots for p in root.rglob("*") if p.is_file()}


def test_only_explicit_owner_can_enroll_and_read(locations, offline_api):
    work, profile, audit = locations
    assert not snapshot(work, profile, audit)
    view = enroll(locations)
    assert submissions(offline_api) == 1
    data = events.inspect_log(audit)
    assert data["bound"] and not data["workspace_verified"] and not data["inference_executed"]
    assert [r["intended_state"] for r in data["events"]] == ["reserved", "dispatched", "succeeded"]
    assert [r["dispatch_possible"] for r in data["events"]] == [False, True, True]
    assert all(
        set(r) == {"sequence", "slot", "condition", "intended_state", "dispatch_possible"}
        for r in data["events"]
    )
    raw = (audit / events.FILENAME).read_bytes()
    for private in (
        str(work),
        str(profile),
        str(audit),
        view.identity,
        "luma",
        "contrast",
        "Bearer",
    ):
        assert private.encode() not in raw and private not in json.dumps(data)
    saved = snapshot(work, profile, audit)
    with pytest.raises(events.AuditError):
        events.prepare(audit, work)
    assert check(work, audit).rows == view.rows
    assert check(work, None, view).blocked and check(work, None).blocked
    assert check(work, None, client.Progress(), "dim").blocked
    assert snapshot(work, profile, audit) == saved and submissions(offline_api) == 1


@pytest.mark.parametrize(
    "damage", ["missing", "copy", "alias", "short", "tail", "oversize", "edit"]
)
def test_damage_blocks_and_is_never_repaired(locations, offline_api, monkeypatch, damage):
    work, profile, audit = locations
    view = enroll(locations)
    log = audit / events.FILENAME
    raw = log.read_bytes()
    if damage in ("missing", "copy"):
        log.rename(audit / "preserved")
        if damage == "copy":
            log.write_bytes(raw)
    elif damage == "alias":
        (audit / "alias").hardlink_to(log)
    else:
        log.write_bytes(
            {
                "short": raw[:-1],
                "tail": raw + b"x",
                "oversize": bytes(events._LIMIT + 1),
                "edit": raw[:100] + bytes([raw[100] ^ 1]) + raw[101:],
            }[damage]
        )
    monkeypatch.setattr(store, "_observed", {})
    original = snapshot(work, profile, audit)
    with pytest.raises(events.AuditError):
        events.inspect_log(audit)
    assert check(work, audit).blocked and check(work, audit, view, "dim").blocked
    assert submissions(offline_api) == 1 and snapshot(work, profile, audit) == original


@pytest.mark.parametrize("rollback", ["external", "local", "loss"])
def test_joint_rollback_or_loss_after_process_exit(locations, offline_api, rollback):
    work, profile, audit = locations
    first = enroll(locations)
    before = snapshot(audit) if rollback == "external" else snapshot(work, profile)
    second = check(work, audit, first, "bright")
    assert second.rows[1].luma == 160
    if rollback == "loss":
        for path in (work, profile):
            path.rename(path.with_suffix(".original"))
            path.mkdir()
    else:
        for path, data in before.items():
            path.write_bytes(data)
    damaged = snapshot(work, profile, audit)
    # A fresh interpreter has no knowledge of the earlier in-memory prefix.
    code = """
import sys, time
from pathlib import Path
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_worker
def forbidden(*args, **kwargs):
    raise AssertionError
probe_worker.run = forbidden
for plan in [(), ("dim",)]:
    task = client.CheckRun(Path(sys.argv[1]), client.Progress(), plan, audit_dir=sys.argv[2])
    until = time.monotonic() + 8
    while task.snapshot().busy and time.monotonic() < until:
        time.sleep(0.01)
    assert not task.snapshot().busy and task.snapshot().problem in ("storage","audit")
"""
    subprocess.run(
        [sys.executable, "-B", "-c", code, str(work), str(audit)], check=True, timeout=30
    )
    assert snapshot(work, profile, audit) == damaged
    assert submissions(offline_api) == 2
    assert len(events.inspect_log(audit)["events"]) == (3 if rollback == "external" else 6)


@pytest.mark.parametrize("stage", ["reserved", "dispatched", "succeeded"])
def test_external_flush_before_commit_cannot_authorize_replay(
    locations, offline_api, monkeypatch, stage
):
    work, profile, audit = locations
    events.prepare(audit, work)
    append = events._Writer.append
    called = []

    def interrupted(self, digest, record=None):
        value = append(self, digest, record)
        if record and record.state == stage:
            called.append(stage)
            raise OSError("private")
        return value

    monkeypatch.setattr(events._Writer, "append", interrupted)
    lost = check(work, audit, client.Progress(), "dim")
    assert called == [stage] and lost.blocked and "private" not in repr(lost)
    assert events.inspect_log(audit)["events"][-1]["intended_state"] == stage
    preserved = snapshot(work, profile, audit)
    monkeypatch.setattr(store, "_observed", {})
    assert check(work, audit).blocked
    assert check(work, audit, client.Progress(), "bright").blocked
    assert submissions(offline_api) == 1 and snapshot(work, profile, audit) == preserved


def test_no_adoption_of_existing_local_log(locations, offline_api, monkeypatch):
    work, profile, audit = locations
    view = check(work, None, client.Progress(), "dim")
    assert not view.blocked and not view.audit_enabled
    events.prepare(audit, work)
    original = snapshot(work, profile, audit)
    monkeypatch.setattr(store, "_observed", {})
    assert check(work, audit).blocked and check(work, audit, view, "bright").blocked
    assert snapshot(work, profile, audit) == original
    assert check(work, None).rows == view.rows and submissions(offline_api) == 1


def test_invalid_locations_and_different_workspace(locations, tmp_path, monkeypatch):
    work, profile, audit = locations
    nested = work / "nested"
    nested.mkdir()
    for path in (Path("relative"), work, nested, profile, audit / "missing"):
        with pytest.raises(events.AuditError):
            events.prepare(path, work)
    assert not snapshot(work, profile, audit)
    events.prepare(audit, work)
    different = tmp_path / "another"
    different.mkdir()
    assert check(different, audit).blocked and not snapshot(different, profile)
    assert not events.inspect_log(audit)["bound"]
    monkeypatch.delenv("USERPROFILE")
    assert check(work, audit).blocked


def test_interrupted_charge_remains_blocked_after_refresh(locations, offline_api, monkeypatch):
    work, _, audit = locations
    events.prepare(audit, work)
    db, identity, seals = client._journal(work, None, create=True, audit_dir=audit)
    with store.open_store(db, identity, checkpoint=seals) as log:
        log.save(store.Record(1, "dim"))
        log.save(store.Record(1, "dim", "dispatched", 1))
    monkeypatch.setattr(store, "_observed", {})
    view = check(work, audit)
    assert view.blocked and view.rows[-1].state == "interrupted"
    assert check(work, audit, view).blocked
    assert [e["intended_state"] for e in events.inspect_log(audit)["events"]] == [
        "reserved",
        "dispatched",
        "interrupted",
    ]
    assert not submissions(offline_api)


def test_audit_changed_while_open_cannot_dispatch_or_echo_paths(locations):
    work, _, audit = locations
    events.prepare(audit, work)
    db, identity, seals = client._journal(work, None, create=True, audit_dir=audit)
    path = audit / events.FILENAME
    with service.supervise(
        db, identity, checkpoint=seals, scope=service.Scope(1, ("dim",))
    ) as owner:
        with path.open("ab") as file:
            file.write(b"incomplete")
        damaged = path.read_bytes()
        denied = (503, {"error": "store_unavailable"})
        assert request(owner) == denied
        assert request(owner) == denied
        assert not owner._ledger.records and path.read_bytes() == damaged


def test_repeated_cancel_and_maximum_event_budget(locations, offline_api):
    work, _, audit = locations
    events.prepare(audit, work)
    db, identity, seals = client._journal(work, None, create=True, audit_dir=audit)
    with store.open_store(db, identity, checkpoint=seals) as log:
        for i in range(1, 65):
            log.save(store.Record(i, "dim"))
            log.save(store.Record(i, "dim", "dispatched", 1))
            log.save(store.Record(i, "dim", "cancelling", 1))
            log.save(store.Record(i, "dim", "cancelled", 1))
    view = check(work, audit)
    assert view.remaining == 0 and not view.blocked
    with pytest.raises(ValueError):
        check(work, audit, view, "dim")
    assert (audit / events.FILENAME).stat().st_size == events._LIMIT
    info = events.inspect_log(audit)
    assert info["event_count"] == 256 and info["events"][-1]["sequence"] == 256
    assert info["events"][-1]["intended_state"] == "cancelled" and not submissions(offline_api)


def test_lost_response_and_repeated_refresh_do_not_duplicate_events(
    locations, offline_api, monkeypatch
):
    work, _, audit = locations
    events.prepare(audit, work)
    call = probe_api._call

    def drop(*args):
        reply = call(*args)
        if args[1] == "POST":
            raise TimeoutError
        return reply

    monkeypatch.setattr(probe_api, "_call", drop)
    pending = check(work, audit, client.Progress(), "dim")
    assert pending.blocked and pending.review.observed
    original = snapshot(audit)
    verified = check(work, audit, pending)
    assert not verified.blocked and verified.recovered.slot == 1
    assert check(work, audit, verified).rows == verified.rows
    assert snapshot(audit) == original and submissions(offline_api) == 1


@pytest.mark.parametrize("event", ["wrong_slot", "backwards", "wrong_pattern", "no_charge"])
def test_review_checks_transition_order_even_with_updated_checksum(locations, event):
    work, _, audit = locations
    enroll(locations)
    path = audit / events.FILENAME
    raw = path.read_bytes()
    prefix = raw[: -events._SIZE]
    last = raw[-events._SIZE : -32]
    index, slot, pattern, state, charge, digest = events._BODY.unpack(last)
    if event == "wrong_slot":
        slot += 1
    elif event == "backwards":
        state = 0
    elif event == "wrong_pattern":
        pattern += 1
    else:
        charge = 0
    body = events._BODY.pack(index, slot, pattern, state, charge, digest)
    path.write_bytes(prefix + body + sha256(prefix[-32:] + body).digest())
    with pytest.raises(events.AuditError):
        events.inspect_log(audit)
    assert check(work, audit).blocked


def test_cli_prepare_inspect_and_no_implicit_repair(locations, monkeypatch, capsys):
    work, profile, audit = locations
    monkeypatch.chdir(work)

    def invoke(action, expected):
        monkeypatch.setattr(sys, "argv", ["probe_audit", action])
        assert cli.main() == expected
        captured = capsys.readouterr()
        assert not captured.err and str(work) not in captured.out
        return json.loads(captured.out)

    monkeypatch.delenv(events.ENVIRONMENT, raising=False)
    assert invoke("prepare", 2)["error"] == "audit_unavailable"
    monkeypatch.setenv(events.ENVIRONMENT, str(audit))
    assert not invoke("prepare", 0)["bound"]
    assert invoke("prepare", 2)["error"] == "audit_unavailable"
    assert not snapshot(work, profile)
    view = check(work, audit, client.Progress(), "dim")
    assert not view.blocked
    assert invoke("prepare", 2)["error"] == "audit_unavailable"
    before = snapshot(audit)
    monkeypatch.chdir(audit.parent)
    work.rename(work.with_suffix(".missing"))
    profile.rename(profile.with_suffix(".missing"))
    report = invoke("inspect", 0)
    assert report["event_count"] == 3 and not report["workspace_verified"]
    assert snapshot(audit) == before


def test_operator_view_and_missing_history(source_app, tmp_path_factory, offline_api, monkeypatch):
    app, engine = source_app
    outside = tmp_path_factory.mktemp("owner-audit")
    profile = tmp_path_factory.mktemp("owner-profile")
    monkeypatch.setenv("USERPROFILE", str(profile))
    monkeypatch.setenv("LOCALAPPDATA", str(profile))
    monkeypatch.setenv(events.ENVIRONMENT, str(outside))
    events.prepare(outside, engine.root)
    assert not enter(app).blocked
    assert any("Independent activity log · Prepared" in c.value for c in app.caption)
    button(app, "Run checks").click().run()
    assert len(settle(app).rows) == 5
    assert any("Verified against this workspace" in c.value for c in app.caption)
    assert events.inspect_log(outside)["event_count"] == 15
    (outside / events.FILENAME).rename(outside / "original")
    button(app, "Refresh log").click().run()
    assert settle(app).blocked and button(app, "Run checks").disabled
    assert any("independent activity log" in t.value for t in app.error)
    assert not app.get("download_button") and submissions(offline_api) == 5
    assert not (outside / events.FILENAME).exists()
    (outside / "original").rename(outside / events.FILENAME)
    button(app, "Refresh log").click().run()
    assert not settle(app).blocked and submissions(offline_api) == 5
