"""Opt-in loopback experiment for fixed synthetic probes. No inference route."""

import io
import json
import re
import socket
import socketserver
import sqlite3
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Thread

from factoryvision.inference import probe_service, probe_store
from factoryvision.inference.capture_probe import MAX_FRAME_BYTES
from factoryvision.inference.probe_access import Endpoint, issue
from factoryvision.inference.probe_caller import WindowsCaller

_HOST = "127.0.0.1"
_BASE = "/v1/probes"
_ROUTE = re.compile(r"/v1/probes/([1-9][0-9]?)(/cancel)?")
_FRAME_ROUTE = re.compile(r"/v1/probes/([1-9][0-9]?)/frames/([a-z_]{1,24})")
_MAX_HEADER = 4096
_MAX_BODY = 128
# Two trusted local owners can query distinct logs while sharing one worker.
_LISTENERS = BoundedSemaphore(2)
_CODES = {
    "invalid_request": 400,
    "forbidden": 403,
    "not_found": 404,
    "conflict": 409,
    "busy": 429,
    "reconciliation_required": 503,
}


def _permission(method, path):
    if method == "GET":
        return "read"
    if method == "POST":
        route = _ROUTE.fullmatch(path)
        return "cancel" if route and route[2] else "submit"
    raise ValueError


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


def _dispatch(owner, method, path, body):
    if method == "GET" and path == _BASE and not body:
        return 200, {"records": [row.public() for row in owner.records()]}
    if method == "POST" and (frame := _FRAME_ROUTE.fullmatch(path)):
        record = owner.submit(int(frame[1]), frame[2], frame=bytes(body))
    elif method == "POST" and path == _BASE:
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_unique)
        if type(data) is not dict or set(data) != {"slot", "condition"}:
            raise ValueError
        record = owner.submit(data["slot"], data["condition"])
    else:
        route = _ROUTE.fullmatch(path)
        if not route or body or method != ("POST" if route[2] else "GET"):
            raise ValueError
        slot = int(route[1])
        record = owner.cancel(slot) if route[2] else owner.status(slot)
    return (202 if record.state in probe_store.ACTIVE else 200), record.public()


class _Handler(BaseHTTPRequestHandler):
    """One bounded request per socket. Use a single absolute deadline for headers and body."""

    _allow_frames = True

    def _operation(self):
        return _permission(self.command, self.path)

    def _route(self, body):
        return _dispatch(self.server.owner, self.command, self.path, body)

    def _receive(self, limit):
        left = self._deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        self.connection.settimeout(left)
        chunk = self.connection.recv(limit)
        if not chunk:
            raise ValueError
        return chunk

    def _request(self):
        message = bytearray()
        while b"\r\n\r\n" not in message:
            if len(message) >= _MAX_HEADER:
                return 431, {"error": "headers_too_large"}
            message.extend(self._receive(_MAX_HEADER - len(message)))
        head, _, body = message.partition(b"\r\n\r\n")
        headers = io.BytesIO(head + b"\r\n\r\n")
        self.raw_requestline = headers.readline()
        original, self.rfile = self.rfile, headers
        try:
            if not self.parse_request():
                raise ValueError
        finally:
            self.rfile = original
        if self.request_version != "HTTP/1.1" or self.requestline != (
            f"{self.command} {self.path} HTTP/1.1"
        ):
            raise ValueError
        h = self.headers
        access = self.server.access
        role = access.authenticate(h.get_all("Authorization", []))
        if role is None:
            return 401, {"error": "unauthorized"}
        if (
            h.defects
            or h.get_all("Host") != [f"{_HOST}:{access.port}"]
            or any(k in h for k in ("Origin", "Transfer-Encoding", "Content-Encoding", "Expect"))
        ):
            raise ValueError
        if role != self._operation() or not self.server.caller.allows(self.connection, access.port):
            return 403, {"error": "forbidden"}
        sizes = h.get_all("Content-Length", ["0"])
        if len(sizes) != 1 or not re.fullmatch(r"0|[1-9][0-9]{0,8}", sizes[0]):
            raise ValueError
        size = int(sizes[0])
        frame = self._allow_frames and self.command == "POST" and _FRAME_ROUTE.fullmatch(self.path)
        if size > (MAX_FRAME_BYTES if frame else _MAX_BODY):
            return 413, {"error": "body_too_large"}
        if frame and not size:
            raise ValueError
        mime = "image/png" if frame else "application/json"
        if size and h.get_all("Content-Type") != [mime]:
            raise ValueError
        if len(body) > size:
            raise ValueError
        if len(body) < size:
            while len(body) < size:
                body.extend(self._receive(size - len(body)))
            # The sender could have disconnected while the body was being read.
            if not self.server.caller.allows(self.connection, access.port):
                return 403, {"error": "forbidden"}
        # The last read or Windows check can finish after the deadline.
        if time.monotonic() >= self._deadline:
            raise TimeoutError
        # A listener can close or a grant can expire while receiving the body.
        if not access.active():
            return 401, {"error": "unauthorized"}
        return self._route(body)

    def send_error(self, *args, **kwargs):
        # parse_request must not echo raw request text or write an HTML error.
        raise ValueError

    def handle(self):
        self._deadline = time.monotonic() + 2.0
        try:
            code, fields = self._request()
        except probe_service.Refused as refused:
            reason = str(refused)
            code, fields = _CODES[reason], {"error": reason}
        except (ValueError, RecursionError):
            code, fields = 400, {"error": "invalid_request"}
        except TimeoutError:
            code, fields = 408, {"error": "request_timeout"}
        except (OSError, sqlite3.Error, probe_store.Unavailable):
            code, fields = 503, {"error": "store_unavailable"}
        data = json.dumps(
            {"source": "synthetic", "inference_executed": False, **fields}, allow_nan=False
        ).encode("ascii")
        self.connection.settimeout(1.0)
        self.wfile.write(
            f"HTTP/1.1 {code} {self.responses[code][0]}\r\n"
            "Cache-Control: no-store\r\nConnection: close\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(data)}\r\n\r\n".encode("ascii")
            + data
        )


class _Loopback(socketserver.TCPServer):
    request_queue_size = 8

    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        # A disconnected client cannot cancel, refund or implicitly resubmit work.
        # Avoid socketserver's raw traceback on stderr.
        pass


@contextmanager
def _listener_slot():
    if not _LISTENERS.acquire(blocking=False):
        raise probe_service.Refused("busy")
    try:
        try:
            caller = WindowsCaller()
        except (AttributeError, OSError, ValueError):
            raise probe_service.Refused("forbidden") from None
        yield caller
    finally:
        _LISTENERS.release()


@contextmanager
def serve(path, identity, *, checkpoint=None, scope=None, standalone_owner=False, session=None):
    """Default to status only. Only a standalone journal permits explicit owner access."""
    if type(standalone_owner) is not bool or (
        standalone_owner and (checkpoint is not None or scope is not None)
    ):
        raise probe_service.Refused("forbidden")
    if scope is None and not standalone_owner and checkpoint is None:
        scope = probe_service.Scope()
    with (
        _listener_slot() as caller,
        probe_service.supervise(
            path, identity, checkpoint=checkpoint, scope=scope, session=session
        ) as owner,
        _listen(caller, owner, _Handler, owner.permits_actions) as listener,
    ):
        yield listener[0]


@contextmanager
def _listen(caller, owner, handler, actions):
    """Both synthetic protocols share caller checks, grant lifetime and shutdown."""
    with _Loopback((_HOST, 0), handler) as server:
        server.caller = caller
        server.owner = owner
        endpoint, server.access = issue(server.server_address[1], actions=actions)
        thread = Thread(target=server.serve_forever, args=(0.05,), name="fv-loopback")
        try:
            thread.start()
            yield endpoint, server.access
        finally:
            server.access.revoke()
            if thread.is_alive():
                server.shutdown()
                thread.join()


def _call(endpoint, method, path, body=None):
    """Local caller only. No proxies, redirects or retry logic."""
    mime = "image/png" if _FRAME_ROUTE.fullmatch(path) else "application/json"
    return _exchange(endpoint, method, path, body, mime, _permission(method, path))


def _exchange(endpoint, method, path, body, mime, permission):
    connection = HTTPConnection(_HOST, endpoint.port, timeout=4)
    try:
        token = {
            "read": endpoint.token,
            "submit": endpoint.submit_token,
            "cancel": endpoint.cancel_token,
        }[permission]
        if token is None:
            raise probe_service.Refused("forbidden")
        headers = {"Authorization": f"Bearer {token}", "Content-Type": mime}
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        limit = 16384 if method == "GET" and path == _BASE else 1024
        payload = response.read(limit + 1)
        if len(payload) > limit or response.getheader("Content-Length") != str(len(payload)):
            raise ValueError("Invalid probe response length.")
        return response.status, json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
    finally:
        connection.close()


def self_check():
    """Exercise a complete launch, stop, reopen and repeat without persistent user state."""
    with TemporaryDirectory(prefix="fv-check-") as directory:
        path = Path(directory) / "probe.sqlite3"
        identity = probe_store.initialize(path)
        request = b'{"slot":1,"condition":"reference"}'
        with serve(path, identity, scope=probe_service.Scope(1, ("reference",))) as endpoint:
            denied = Endpoint(endpoint.port, "")
            if _call(denied, "GET", _BASE + "/1")[0] != 401:
                raise RuntimeError
            viewer = endpoint.read_only()
            if _call(viewer, "GET", _BASE)[1].get("records") != []:
                raise RuntimeError
            wrong_role = Endpoint(endpoint.port, endpoint.submit_token)
            if _call(wrong_role, "GET", _BASE)[0] != 403:
                raise RuntimeError
            code, _ = _call(endpoint, "POST", _BASE, request)
            if code != 202:
                raise RuntimeError
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                code, report = _call(endpoint, "GET", _BASE + "/1")
                if code != 202:
                    break
                time.sleep(0.025)
            if code != 200 or report.get("state") != "succeeded" or report.get("luma_mean") != 128:
                raise RuntimeError
            if _call(endpoint, "POST", _BASE + "/1/cancel") != (200, report):
                raise RuntimeError
        with serve(path, identity, standalone_owner=True) as reopened:
            previous = Endpoint(reopened.port, endpoint.token)
            if _call(previous, "GET", _BASE + "/1")[0] != 401:
                raise RuntimeError
            if _call(reopened, "POST", _BASE, request) != (200, report):
                raise RuntimeError
        return {**report, "reopened": True, "token_rotated": True, "roles_checked": True}


if __name__ == "__main__":
    try:
        print(json.dumps(self_check()))
    except Exception:
        print(
            json.dumps(
                {"source": "synthetic", "state": "check_failed", "inference_executed": False}
            )
        )
        raise SystemExit(2) from None
