"""Exercise the actual HTTP handler with in-memory streams and no network access."""

import io
import json
from types import SimpleNamespace

import pytest

from factoryvision import probe_api as api
from factoryvision.inference import probe_service, probe_store, probe_worker
from factoryvision.inference.probe_access import ListenerAccess

_REQUEST = b'{"slot":1,"condition":"dim"}'
_TOKEN = "c" * 64
_SUBMIT = "d" * 64
_CANCEL = "e" * 64
_AUTH = f"Authorization: Bearer {_TOKEN}\r\n"


class _Connection:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.reply = bytearray()

    def makefile(self, mode, buffering):
        return io.BytesIO()

    def settimeout(self, value):
        assert 0 < value <= 2

    def recv(self, size):
        if not self.chunks:
            return b""
        chunk = self.chunks.pop(0)
        if len(chunk) > size:
            self.chunks.insert(0, chunk[size:])
        return chunk[:size]

    def sendall(self, data):
        self.reply.extend(data)


_LOCAL_CALLER = SimpleNamespace(allows=lambda conn, port: True)


def _exchange(owner, *chunks, access=None, caller=_LOCAL_CALLER):
    conn = _Connection(chunks)
    endpoint = api.Endpoint(50000, _TOKEN, _SUBMIT, _CANCEL)
    server = SimpleNamespace(owner=owner, access=access or ListenerAccess(endpoint), caller=caller)
    assert all(secret not in repr(endpoint) for secret in (_TOKEN, _SUBMIT, _CANCEL))
    api._Handler(conn, ("127.0.0.1", 0), server)
    head, body = conn.reply.split(b"\r\n\r\n", 1)
    assert b"Connection: close" in head and b"Cache-Control: no-store" in head
    assert b"private" not in conn.reply
    assert all(secret.encode() not in conn.reply for secret in (_TOKEN, _SUBMIT, _CANCEL))
    assert f"Content-Length: {len(body)}".encode() in head
    result = json.loads(body)
    assert result.pop("source") == "synthetic" and result.pop("inference_executed") is False
    return int(head.split()[1]), result


def request(
    owner=None,
    method="POST",
    path="/v1/probes",
    body=_REQUEST,
    *,
    auth=None,
    access=None,
    caller=_LOCAL_CALLER,
    host="127.0.0.1:50000",
    mime="application/json",
    extra="",
    size=None,
):
    length = len(body) if size is None else size
    if auth is None:
        token = _TOKEN if method == "GET" else _CANCEL if path.endswith("/cancel") else _SUBMIT
        auth = f"Authorization: Bearer {token}\r\n"
    head = (
        f"{method} {path} HTTP/1.1\r\nHost: {host}\r\n{auth}{extra}"
        f"Content-Type: {mime}\r\nContent-Length: {length}\r\n\r\n"
    ).encode()
    return _exchange(owner, head[:21], head[21:], body, access=access, caller=caller)


@pytest.mark.parametrize("auth", ["", "Authorization: Bearer private\r\n", _AUTH * 2])
def test_unauthorized_requests_cannot_observe_or_create_a_record(auth):
    for method, path in (
        ("GET", "/v1/probes"),
        ("GET", "/v1/probes/1"),
        ("GET", "/v1/probes/2"),
        ("POST", "/v1/probes"),
        ("POST", "/v1/probes/1/cancel"),
    ):
        assert request(method=method, path=path, auth=auth) == (401, {"error": "unauthorized"})


@pytest.mark.parametrize(
    "params",
    [
        {"host": "localhost:50000"},
        {"extra": "Host: 127.0.0.1:50000\r\n"},
        {"extra": "Origin: http://example.invalid\r\n"},
        {"extra": "Transfer-Encoding: chunked\r\n"},
        {"extra": "Content-Length: 1\r\n"},
        {"size": "-1"},
        {"size": "03"},
        {"size": 96},
        {"mime": "image/png"},
        {"body": b"\xff"},
        {"body": b"[]"},
        {"body": b'{"slot":1,"condition":"dim","condition":"dim"}'},
        {"body": b'{"slot":1,"condition":"dim","image":"private"}'},
        {"path": "/v1/probes/1/cancel"},
        {"path": "/v1/probes?private"},
        {"path": "//v1/probes"},
        {"path": "/v1/probes/01", "body": b"", "method": "GET"},
        {"path": "/v1/probes/1", "body": b"", "method": "DELETE"},
    ],
)
def test_reject_ambiguous_or_unbounded_input_before_service(params):
    assert request(**params) == (400, {"error": "invalid_request"})


def test_partial_headers_limits_and_deadline(monkeypatch):
    assert _exchange(None, b"x" * 4097)[0] == 431
    assert _exchange(None, b"nonsense\r\n\r\n")[0] == 400
    assert _exchange(None, b"GET /private\r\n\r\n")[0] == 400
    assert _exchange(None, b"GET / HTTP/1.1\r\n")[0] == 400
    assert request(size=129)[0] == 413
    clock = iter((1.0, 3.1))
    monkeypatch.setattr(api, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    assert _exchange(None, b"anything") == (408, {"error": "request_timeout"})


def test_handler_through_persistent_worker_contract(tmp_path, monkeypatch):
    path = tmp_path / "local.sqlite3"
    journal_id = probe_store.initialize(path)

    def delayed(condition, cancel, charge, *, deadline):
        assert cancel.wait(5)
        return probe_worker.Outcome("cancelled")

    monkeypatch.setattr(probe_worker, "run", delayed)
    with probe_service.supervise(path, journal_id) as owner:
        assert request(owner, "GET", "/v1/probes", b"") == (200, {"records": []})
        for slot in (True, 0, 65, "1"):
            body = json.dumps({"slot": slot, "condition": "dim"}).encode()
            assert request(owner, body=body)[0] == 400
        assert request(owner, body=_REQUEST.replace(b"dim", b"private"))[0] == 400
        assert request(owner, "GET", "/v1/probes/1", b"")[0] == 404
        status, result = request(owner)
        assert status == 202 and result["state"] == "reserved" and not result["dispatch_possible"]
        assert request(owner, "GET", "/v1/probes", b"") == (200, {"records": [result]})
        assert request(owner) == (status, result)
        assert request(owner, "GET", "/v1/probes/1", b"") == (status, result)
        assert request(owner, body=_REQUEST.replace(b"dim", b"bright"))[0] == 409
        assert request(owner, body=_REQUEST.replace(b"1", b"2"))[0] == 429
        status, result = request(owner, "POST", "/v1/probes/1/cancel", b"")
        assert status == 202 and result["state"] == "cancelling"
    assert request(owner)[0] == 503
    with probe_service.supervise(path, journal_id) as owner:
        status, result = request(owner)
        assert status == 200 and result["state"] == "cancelled"
        assert request(owner, "GET", "/v1/probes", b"") == (200, {"records": [result]})
    assert _TOKEN.encode() not in path.read_bytes()


def test_listener_lifecycle_with_no_network_connections(tmp_path):
    path = tmp_path / "local.sqlite3"
    identity = probe_store.initialize(path)
    with api.serve(path, identity) as one:
        assert 0 < one.port <= 65535
    with api.serve(path, identity) as two:
        assert one.token != two.token and len(two.token) == 64
    assert one.token.encode() not in path.read_bytes()
