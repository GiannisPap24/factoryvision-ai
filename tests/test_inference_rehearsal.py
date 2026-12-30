"""Disposable diagnostic roles, fixed generated frames and no inference adapters."""

import json
import os
import secrets
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import replace
from threading import Event
from types import SimpleNamespace

import pytest
from test_probe_accounts import admin as admin
from test_probe_accounts import create
from test_probe_api import _Connection

from factoryvision import inference_rehearsal as api
from factoryvision import probe_api
from factoryvision.inference import api_rehearsal as service
from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_service, probe_store
from factoryvision.inference import probe_worker as worker
from factoryvision.inference.probe_access import Endpoint
from factoryvision.inference.probe_service import Refused

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows loopback and Job Objects")


@pytest.fixture(autouse=True)
def offline_listener(monkeypatch):
    """Drive the production handler and credentials without connecting any socket."""
    monkeypatch.setattr(probe_store, "_observed", {})
    servers = {}

    @contextmanager
    def listen(caller, owner, handler, actions):
        port = 50000 + len(servers)
        endpoint, access = probe_api.issue(port, actions=actions)
        servers[port] = handler, SimpleNamespace(owner=owner, access=access, caller=caller)
        try:
            yield endpoint, access
        finally:
            access.revoke()

    def send(endpoint, method, path, body, mime, permission):
        handler, server = servers[endpoint.port]
        token = {
            "read": endpoint.token,
            "submit": endpoint.submit_token,
            "cancel": endpoint.cancel_token,
        }[permission]
        if token is None:
            raise Refused("forbidden")
        data = body or b""
        head = (
            f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{endpoint.port}\r\n"
            f"Authorization: Bearer {token}\r\nContent-Type: {mime}\r\n"
            f"Content-Length: {len(data)}\r\n\r\n"
        ).encode()
        conn = _Connection([head, data])
        handler(conn, ("127.0.0.1", 0), server)
        raw, answer = conn.reply.split(b"\r\n\r\n", 1)
        assert b"Cache-Control: no-store" in raw and token.encode() not in answer
        return int(raw.split()[1]), json.loads(answer)

    monkeypatch.setattr(probe_api.WindowsCaller, "allows", lambda *a: True)
    monkeypatch.setattr(probe_api, "_listen", listen)
    monkeypatch.setattr(probe_api, "_exchange", send)


@pytest.fixture
def roles(tmp_path, admin):
    return create(tmp_path, admin, "operator"), create(tmp_path, admin, "supervisor")


def finished(channel):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        code, data = channel.status()
        if code != 202:
            assert code == 200
            return data
        time.sleep(0.01)
    pytest.fail("Missing terminal outcome")


def success():
    return worker.Outcome("succeeded", service._REFERENCE, usage=worker.Usage(10, 10000))


def test_native_cli_reports_limits_usage_and_recovery(capsys):
    assert api.main() == 0
    data = json.loads(capsys.readouterr().out)
    assert data["source"] == "synthetic" and data["state"] == "succeeded"
    assert not any(
        data[k]
        for k in (
            "inference_executed",
            "trained_models_allowed",
            "real_inputs_allowed",
            "retry_allowed",
        )
    )
    assert data["duplicate_preserved"] and data["reopened_status_only"]
    assert data["execution_ms"] == 5000 and data["user_cpu_ms"] == 2000
    assert 0 <= data["worker_observed"]["user_cpu_ms"] <= data["user_cpu_ms"]
    assert 0 < data["worker_observed"]["peak_job_bytes"] <= data["job_memory_mib"] * 1024**2
    assert "score" not in data and "request_id" not in data


def test_disposable_cli_fixed_failure(monkeypatch, capsys):
    def fail():
        raise OSError("private")

    monkeypatch.setattr(api, "self_check", fail)
    assert api.main() == 2
    assert json.loads(capsys.readouterr().out) == {
        "source": "synthetic",
        "inference_executed": False,
        "state": "check_failed",
    }


def test_no_owner_wrong_role_missing_or_revoked_credential(tmp_path, roles, admin):
    operator, supervisor = roles
    for pair in [(None, None), (operator, operator), (operator, admin), (supervisor, operator)]:
        with pytest.raises(Refused, match="forbidden"), api.serve(tmp_path, *pair):
            pytest.fail("wrong role")
    assert not (tmp_path / service.DIRECTORY).exists()
    with api.serve(tmp_path, *roles) as ch:
        assert ch.status()[0] == 404
        accounts.disable(tmp_path, admin, "supervisor")
        for action in (ch.policy, ch.status, ch.submit, ch.cancel):
            assert action()[0] == 403
    with pytest.raises(Refused), api.serve(tmp_path, *roles, previous=ch.receipt):
        pytest.fail("revoked")


def test_synthetic_contract_refuses_payload_or_identity_substitution(tmp_path, roles, monkeypatch):
    monkeypatch.setattr(worker, "run", lambda *a, **kw: pytest.fail("dispatched"))
    with api.serve(tmp_path, *roles) as channel:
        code, policy = channel.policy()
        assert code == 200 and policy["queue_capacity"] == 0 and policy["max_requests"] == 1
        data = channel.receipt.request()
        for patch in (
            {"input": "private.png"},
            {"input": "live"},
            {"artifact": "autoencoder"},
            {"artifact": "other"},
            {"profile": "gpu"},
            {"request_id": "a" * 32},
            {"actor": "operator"},
            {"model": "other"},
            {"token": "secret"},
            {"input": None},
            {"profile": 1},
            {"profile": True},
            {"artifact": {}},
        ):
            body = json.dumps(data | patch, separators=(",", ":")).encode()
            code, result = channel._call("POST", api.BASE, body)
            assert code in (400, 403, 413) and result["inference_executed"] is False
            assert not set(result) - {"source", "inference_executed", "error"}
        for raw in (b"[]", b'{"input":"a","input":"b"}', b"\xff", b"{}", b'{"slot":1}', b""):
            assert channel._call("POST", api.BASE, raw)[0] == 400
        assert channel._call("POST", api.BASE, b"x" * 129)[0] == 413
        assert channel._call("POST", api.BASE + "/" + "a" * 32 + "/cancel")[0] == 403
        assert channel._call("GET", api.BASE + "/" + "a" * 32)[0] == 403
        assert channel._call("GET", api.BASE + "/policy", b"{}")[0] == 400
        assert channel._call("GET", "/v1/probes")[0] == 400
        assert channel._call("POST", "/v1/probes", b'{"slot":1,"condition":"reference"}')[0] == 400
        assert channel._call("POST", "/v1/probes/1/frames/reference", b"x" * 129)[0] == 413
        assert (
            probe_api._exchange(channel.endpoint, "POST", api.BASE, b"png", "image/png", "submit")[
                0
            ]
            == 400
        )
        assert channel.status()[0] == 404
        assert channel.receipt.binding not in repr(channel)
        with pytest.raises(ValueError):
            channel._call("DELETE", api.BASE)
    with api.serve(tmp_path, *roles, previous=channel.receipt) as reopened:
        assert reopened.status()[0] == 404 and reopened.endpoint.submit_token is None
        with pytest.raises(Refused):
            reopened.submit()
    with pytest.raises(Refused, match="reconciliation_required"), api.serve(tmp_path, *roles):
        pytest.fail("recreated")
    with (
        pytest.raises(Refused),
        probe_api.serve(
            tmp_path / service.JOURNAL,
            channel.receipt.request_id,
            checkpoint=tmp_path / service.SEAL,
            scope=probe_service.Scope(1, ("bright",)),
        ),
    ):
        pytest.fail("cross-protocol access")


def test_listener_caller_and_action_authority(tmp_path, roles, monkeypatch):
    with api.serve(tmp_path, *roles) as channel:
        port = channel.endpoint.port
        wrong = api.Channel(Endpoint(port, channel.endpoint.submit_token), channel.receipt)
        assert wrong.status()[0] == 403
        viewer = replace(channel, endpoint=channel.endpoint.read_only())
        with pytest.raises(Refused):
            viewer.cancel()
        with pytest.raises(Refused):
            viewer.submit()
        with monkeypatch.context() as patch:
            patch.setattr(probe_api.WindowsCaller, "allows", lambda *a: False)
            assert channel.submit()[0] == 403
        assert channel.status()[0] == 404
    with api.serve(tmp_path, *roles, previous=channel.receipt) as review:
        old = replace(review, endpoint=Endpoint(review.endpoint.port, channel.endpoint.token))
        assert old.status()[0] == 401


@pytest.mark.parametrize("charged", [False, True])
def test_cancel_before_or_after_dispatch_preserves_charge_and_no_replay(
    tmp_path, roles, monkeypatch, charged
):
    entered, release = Event(), Event()
    calls = []

    def hold(condition, cancel, charge, frame, *, deadline, rehearsal):
        calls.append(condition)
        assert rehearsal and frame == service._approved_frame()
        if charged:
            assert charge()
        entered.set()
        assert release.wait(5)
        if not charged:
            assert not charge()
        return success()

    monkeypatch.setattr(worker, "run", hold)
    with api.serve(tmp_path, *roles) as channel:
        try:
            assert channel.submit()[0] == 202 and entered.wait(5)
            assert channel.submit()[0] == 202
            assert channel.cancel()[1]["state"] == "cancelling"
        finally:
            release.set()
        result = finished(channel)
        assert result["state"] == "cancelled" and result["dispatch_possible"] is charged
        assert channel.submit() == channel.cancel() == (200, result)
        assert not result["retry_allowed"] and "luma_mean" not in result
    with api.serve(tmp_path, *roles, previous=channel.receipt) as review:
        assert review.status() == (200, result)
        assert review.endpoint.cancel_token is review.endpoint.submit_token is None
    assert calls == ["reference"]


@pytest.mark.parametrize("when", ["before", "after", "commit"])
def test_account_loss_cannot_publish_or_resume(tmp_path, roles, admin, monkeypatch, when):
    def revoke():
        accounts.disable(tmp_path, admin, "operator")

    original = probe_store._Store.save

    def save(ledger, row):
        original(ledger, row)
        if row.state == "dispatched" and when == "commit":
            revoke()

    monkeypatch.setattr(probe_store._Store, "save", save)

    def deny(condition, cancel, charge, *args, **kwargs):
        if when == "before":
            revoke()
        if when == "after":
            assert charge()
            revoke()
            return success()
        assert not charge()
        return worker.Outcome("cancelled")

    monkeypatch.setattr(worker, "run", deny)
    with api._serve(tmp_path, *roles) as (channel, owner):
        assert channel.submit()[0] == 202
        task = owner._task
        if task is not None:
            task.join(5)
        assert channel.status()[0] == 403
        row = owner._ledger.records[1]
        assert row.state == "cancelled" and row.charged == int(when != "before")
        assert row.luma is row.contrast is None


@pytest.mark.parametrize("field", ["child", "frame", "budget"])
def test_identity_and_limits_fail_before_creation(tmp_path, roles, monkeypatch, field):
    if field == "child":
        monkeypatch.setattr(worker, "_CHILD", "unapproved diagnostic")
    if field == "frame":
        monkeypatch.setattr(service.capture_probe, "pattern_png", lambda _: b"other")
    if field == "budget":
        monkeypatch.setattr(worker, "REHEARSAL_CPU_MS", 3000)
    with pytest.raises(Refused), api.serve(tmp_path, *roles):
        pytest.fail("drift")
    assert not (tmp_path / service.DIRECTORY).exists()


@pytest.mark.parametrize("cut", ["reserved", "dispatched", "cancelling", "succeeded"])
def test_fresh_process_recovery_after_committed_transition(tmp_path, admin, monkeypatch, cut):
    passwords = [secrets.token_urlsafe(27) for _ in range(2)]
    roles = ("operator", "supervisor")
    for role, secret in zip(roles, passwords, strict=True):
        accounts.provision(tmp_path, admin, role, role, secret)
    # Private pipe only. A durable reservation or dispatch survives immediate process exit.
    script = """
import sys,json,os,time
from pathlib import Path
from dataclasses import asdict
from types import SimpleNamespace
from factoryvision.inference import api_rehearsal as r, probe_accounts as a
cut=sys.argv[1]
root=Path.cwd()
logins=zip(("operator","supervisor"),json.load(sys.stdin),strict=True)
sessions=[a.login(root,role,password) for role,password in logins]
save=r.store._Store.save
def disconnect(store,row):
    save(store,row)
    if row.state==cut:
        os._exit(73)
r.store._Store.save=disconnect
with r.supervise(root,*sessions) as owner:
    owner.access=SimpleNamespace(active=lambda:True)
    print(json.dumps(asdict(owner.receipt)),flush=True)
    if cut=="cancelling":
        def paused(condition,cancel,charge,frame,*,deadline,rehearsal):
            cancel.wait(4)
            return r.worker.Outcome("cancelled")
        r.worker.run=paused
    owner.request(owner.receipt.request())
    if cut=="cancelling":
        owner.cancel(1)
    for i in range(1000):
        time.sleep(0.005)
"""
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-c", script, cut],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        timeout=18,
        check=False,
        input=json.dumps(passwords),
    )
    assert proc.returncode == 73
    point = service.Receipt(**json.loads(proc.stdout))
    sessions = [
        accounts.login(tmp_path, role, secret)
        for role, secret in zip(roles, passwords, strict=True)
    ]
    monkeypatch.setattr(worker, "run", lambda *a, **kw: pytest.fail("replayed"))
    for _ in range(2):
        with api.serve(tmp_path, *sessions, previous=point) as recovery:
            code, data = recovery.status()
            assert code == 200
            assert data["state"] == ("succeeded" if cut == "succeeded" else "interrupted")
            assert data["dispatch_possible"] is (cut in ("dispatched", "succeeded"))
            assert data["reconciliation_required"] is (cut != "succeeded")
            assert data["retry_allowed"] is data["inference_executed"] is False
            with pytest.raises(Refused):
                recovery.submit()
    with pytest.raises(Refused), api.serve(tmp_path, *sessions):
        pytest.fail("fresh launch reused existing work")


def test_recovery_requires_original_receipt_actors_and_files(tmp_path, admin, roles):
    with api.serve(tmp_path, *roles) as ch:
        point = ch.receipt
    for wrong in [replace(point, binding="0" * 64), replace(point, request_id="bad"), object()]:
        with pytest.raises(Refused), api.serve(tmp_path, *roles, previous=wrong):
            pytest.fail("unbound receipt")
    alternate = create(tmp_path, admin, "operator", "alternate")
    with pytest.raises(Refused), api.serve(tmp_path, alternate, roles[1], previous=point):
        pytest.fail("another account")
    seal = tmp_path / service.SEAL
    content = seal.read_bytes()
    seal.write_bytes(b"x" * 32)
    with pytest.raises(probe_store.Unavailable), api.serve(tmp_path, *roles, previous=point):
        pytest.fail("invalid seal")
    assert seal.read_bytes() == b"x" * 32 and len(content) == 32


def test_relocated_rehearsal_cannot_be_opened_as_a_probe(tmp_path, roles, monkeypatch):
    with api.serve(tmp_path, *roles) as channel:
        point = channel.receipt
    folder = tmp_path / service.DIRECTORY
    other = tmp_path / "relocated"
    assert folder.resolve().is_relative_to(tmp_path.resolve())
    assert other.resolve().is_relative_to(tmp_path.resolve())
    folder.rename(other)
    moved = other / service.JOURNAL.name
    seal = tmp_path / service.SEAL
    monkeypatch.setattr(probe_store, "_observed", {})
    with (
        pytest.raises(probe_store.Unavailable),
        probe_api.serve(
            moved, point.request_id, checkpoint=seal, scope=probe_service.Scope(1, ("bright",))
        ),
    ):
        pytest.fail("wrong protocol")
    with (
        pytest.raises(Refused),
        probe_api.serve(
            moved,
            point.request_id,
            checkpoint=probe_store.RehearsalSeal(seal),
            scope=probe_service.Scope(1, ("reference",)),
        ),
    ):
        pytest.fail("wrong supervisor")
    with pytest.raises(Refused, match="reconciliation_required"), api.serve(tmp_path, *roles):
        pytest.fail("lost store")
    assert not folder.exists()


@pytest.mark.parametrize("kind", ["inputs", "usage", "timeout", "uncertain", "failure", "deadline"])
def test_false_success_and_uncertain_work_never_produce_a_result(
    tmp_path, roles, monkeypatch, kind
):
    def run(condition, cancel, charge, *args, **kwargs):
        assert charge()
        if kind == "inputs":
            return replace(success(), readings=(130.0, 12.0))
        if kind == "usage":
            return replace(success(), usage=None)
        if kind == "uncertain":
            return replace(success(), cleanup_confirmed=False)
        if kind == "deadline":
            monkeypatch.setattr(worker, "expired", lambda deadline: True)
            return success()
        return worker.Outcome("timed_out" if kind == "timeout" else "failed")

    monkeypatch.setattr(probe_service, "_CLEANUP_UNCERTAIN", Event())
    monkeypatch.setattr(worker, "run", run)
    with api.serve(tmp_path, *roles) as channel:
        assert channel.submit()[0] == 202
        result = finished(channel)
        expected = {
            "inputs": "failed",
            "usage": "unknown",
            "uncertain": "unknown",
            "deadline": "timed_out",
            "timeout": "timed_out",
            "failure": "failed",
        }[kind]
        assert result["state"] == expected and result["dispatch_possible"]
        assert result["reconciliation_required"] is (expected == "unknown")
        assert "score" not in result and "luma_mean" not in result
        assert channel.submit() == (200, result)
    with api.serve(tmp_path, *roles, previous=channel.receipt) as review:
        assert review.status() == (200, result) and review.endpoint.submit_token is None


def test_shared_capacity_and_dispatch_policy_change(tmp_path, roles, monkeypatch):
    with api.serve(tmp_path, *roles) as ch:
        with probe_service._WORKER:
            assert ch.submit()[0] == 429 and ch.status()[0] == 404

        def drift(condition, cancel, charge, *args, **kwargs):
            monkeypatch.setattr(service, "_artifact_digest", lambda: "b" * 64)
            assert not charge()
            return worker.Outcome("cancelled")

        monkeypatch.setattr(worker, "run", drift)
        assert ch.submit()[0] == 202
        assert not finished(ch)["dispatch_possible"]


def test_native_cpu_limit_readback_mismatch_stops_before_launch(monkeypatch):
    original = worker._RehearsalProcess.query

    def changed(self, job, cls, structure):
        value = original(self, job, cls, structure)
        if cls == 9 and value.basic.process_time:
            value.basic.process_time = 0
        return value

    monkeypatch.setattr(worker._RehearsalProcess, "query", changed)
    monkeypatch.setattr(
        worker._RehearsalProcess, "launch_capture", lambda *a: pytest.fail("launch")
    )
    outcome = worker.run("reference", Event(), lambda: pytest.fail("dispatch"), rehearsal=True)
    assert outcome.state == "unknown" and outcome.cleanup_confirmed and not outcome.readings


@pytest.mark.parametrize(
    ("ticks", "peak", "expected"),
    [(20_000_000, 1024, "timed_out"), (0, 0, "failed"), (1, 300 * 1024**2, "failed")],
)
def test_over_budget_reply_withheld(ticks, peak, expected):
    def query(job, cls, structure):
        return SimpleNamespace(times=(ticks,), peak_job=peak)

    process = SimpleNamespace(job=object(), query=query)
    result = worker._RehearsalProcess.result(process)
    assert result == worker.Outcome(expected)
