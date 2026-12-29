"""Windows ownership, admission failures and least privilege without network requests."""

import os
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_probe_api import _SUBMIT, request

from factoryvision import probe_api as api
from factoryvision.inference import probe_caller as win
from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store
from factoryvision.inference.capture_probe import pattern_png

_HOST = "127.0.0.1"
_PEER = 43210
_PORT = 50000
_PID = os.getpid()
_ROW = (5, 0x0100007F, socket.htons(_PEER), 0x0100007F, socket.htons(_PORT), _PID, 0)
_CLIENT = SimpleNamespace(getpeername=lambda: (_HOST, _PEER), getsockname=lambda: (_HOST, _PORT))


def _query(buffer, size, sort):
    assert not sort
    if buffer is None:
        size._obj.value = 128
        return 122
    # Windows may leave extra room beyond the last declared row.
    win._COUNT.pack_into(buffer, 0, 1)
    win._ROW.pack_into(buffer, 4, *_ROW)
    size._obj.value = 40
    return 0


def test_client_direction_and_full_tuple_required():
    rev = (*_ROW[:2], _ROW[4], _ROW[3], _ROW[2], *_ROW[5:])
    assert not win._owns_connection([rev], _PID, _PEER, _PORT)
    assert win._owns_connection([rev, _ROW], _PID, _PEER, _PORT)
    assert not win._owns_connection([_ROW, _ROW], _PID, _PEER, _PORT)
    other = (*_ROW[:5], _PID + 1, 0)
    assert not win._owns_connection([_ROW, other], _PID, _PEER, _PORT)
    for index in range(6):
        altered = list(_ROW)
        altered[index] += 1
        assert not win._owns_connection([rev, altered], _PID, _PEER, _PORT)


@pytest.mark.parametrize("error", ["denied", "large", "changed", "truncated", "size", "empty"])
def test_snapshot_failures_are_bounded(error):
    calls = 0

    def query(buffer, size, sort):
        nonlocal calls
        calls += 1
        if error == "denied":
            return 5
        if error == "large":
            size._obj.value = win._MAX_TABLE + 1
            return 122
        if error == "changed":
            size._obj.value = calls * 32
            return 122
        if error == "empty":
            return 0
        status = _query(buffer, size, sort)
        if buffer is not None:
            size._obj.value = 31 if error == "truncated" else 129
        return status

    with pytest.raises(OSError):
        win._tcp_table(query)
    assert calls == {"changed": 3, "truncated": 2, "size": 2}.get(error, 1)


def test_lookup_requires_live_token_instance_logon_and_session(monkeypatch):
    guard = win.WindowsCaller()
    monkeypatch.setattr(guard, "_query", _query)
    assert guard.allows(_CLIENT, _PORT)
    assert not guard.allows(_CLIENT, _PORT + 1)
    for peer in [("127.0.0.2", _PEER), (_HOST, 0), (_HOST, _PORT)]:
        other = SimpleNamespace(
            getpeername=Mock(return_value=peer), getsockname=_CLIENT.getsockname
        )
        assert not guard.allows(other, _PORT)
    token, session = guard._identity
    guard._identity = token, session + 1
    assert not guard.allows(_CLIENT, _PORT)
    for offset in (0, 8):
        changed = bytearray(token)
        changed[offset] ^= 1
        guard._identity = bytes(changed), session
        assert not guard.allows(_CLIENT, _PORT)
    guard._identity = token, session
    monkeypatch.setattr(guard, "_pid", _PID + 1)
    assert not guard.allows(_CLIENT, _PORT)


@pytest.mark.parametrize("failure", ["table", "open", "info", "size", "close"])
def test_native_failures_deny_and_release_query_handle(failure, monkeypatch):
    guard = win.WindowsCaller()
    closed = Mock(wraps=guard._close)
    monkeypatch.setattr(guard, "_close", closed)
    monkeypatch.setattr(guard, "_query", _query)
    if failure == "table":
        monkeypatch.setattr(guard, "_query", Mock(side_effect=OSError("private")))
    elif failure == "open":
        monkeypatch.setattr(guard, "_open", Mock(return_value=0))
    elif failure == "close":

        def report_failure(token):
            closed(token)
            return 0

        monkeypatch.setattr(guard, "_close", report_failure)
    else:
        monkeypatch.setattr(guard, "_info", Mock(return_value=int(failure == "size")))
    assert not guard.allows(_CLIENT, _PORT)
    assert closed.call_count == int(failure not in ("open", "table"))


def test_unavailable_at_start_does_not_open_store_or_consume_listener(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.sqlite3"
    identity = store.initialize(path)
    with monkeypatch.context() as patch:
        supervise = Mock(side_effect=AssertionError)
        patch.setattr(service, "supervise", supervise)
        patch.setattr(api, "WindowsCaller", Mock(side_effect=OSError("private")))
        for _ in range(3):
            with pytest.raises(service.Refused, match="^forbidden$"), api.serve(path, identity):
                pytest.fail("A listener opened without a Windows identity")
        supervise.assert_not_called()
    with api.serve(path, identity) as endpoint:
        assert endpoint.token and endpoint.submit_token is None


@pytest.mark.parametrize(
    "arguments",
    [
        {"method": "GET", "path": "/v1/probes", "body": b""},
        {"method": "GET", "path": "/v1/probes/1", "body": b""},
        {},
        {"path": "/v1/probes/1/frames/dim", "body": pattern_png("dim"), "mime": "image/png"},
        {"path": "/v1/probes/1/cancel", "body": b""},
    ],
)
def test_foreign_process_rejected_before_service_even_with_valid_role_and_headers(arguments):
    caller = SimpleNamespace(allows=Mock(return_value=False))
    result = request(
        caller=caller, extra=f"X-Process-Id: {_PID}\r\nX-Windows-User: private\r\n", **arguments
    )
    assert result == (403, {"error": "forbidden"})
    caller.allows.assert_called_once()


def test_authentication_and_role_precede_windows_lookup():
    caller = SimpleNamespace(allows=Mock(side_effect=AssertionError))
    assert request(caller=caller, auth="")[0] == 401
    assert (
        request(caller=caller, method="GET", body=b"", auth=f"Authorization: Bearer {_SUBMIT}\r\n")[
            0
        ]
        == 403
    )
    caller.allows.assert_not_called()


def test_sender_disappearing_during_body_cannot_reserve_a_slot():
    caller = SimpleNamespace(allows=Mock(side_effect=[True, False]))
    assert request(caller=caller) == (403, {"error": "forbidden"})
    assert caller.allows.call_count == 2


def test_windows_check_cannot_extend_admission_deadline(monkeypatch):
    clock = SimpleNamespace(now=0.0, monotonic=lambda: clock.now)
    monkeypatch.setattr(api, "time", clock)

    def slow_check(connection, port):
        clock.now = 2.0
        return True

    caller = SimpleNamespace(allows=slow_check)
    assert request(method="GET", body=b"", caller=caller) == (408, {"error": "request_timeout"})


@pytest.mark.parametrize("state", ["unknown", "reserved", "cleanup"])
@pytest.mark.parametrize("standalone", [False, True])
def test_unresolved_execution_issues_only_status(state, standalone, monkeypatch, tmp_path):
    path = tmp_path / "probe.sqlite3"
    identity = store.initialize(path)
    first = 1
    if state == "cleanup":
        monkeypatch.setattr(service, "cleanup_uncertain", lambda: True)
    else:
        with store.open_store(path, identity) as ledger:
            ledger.save(store.Record(1, "dim"))
            if state == "unknown":
                ledger.save(store.Record(1, "dim", "dispatched", 1))
                ledger.save(store.Record(1, "dim", "unknown", 1))
        first = 2
    scope = None if standalone else service.Scope(first, ("dim",))
    with api.serve(path, identity, scope=scope, standalone_owner=standalone) as endpoint:
        assert endpoint.token and endpoint.cancel_token is endpoint.submit_token is None
