"""6A.20 synthetic loopback rehearsal. No uploads, inference adapter or model access."""

import json
import re
import secrets
import time
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass

from factoryvision import probe_api
from factoryvision.inference import api_rehearsal as rehearsal
from factoryvision.inference import probe_accounts, probe_store
from factoryvision.inference.probe_access import Endpoint

BASE = "/v1/inference-rehearsals"
_ITEM = re.compile(BASE + r"/([0-9a-f]{32})(/cancel)?")


def _permission(method, path):
    if method == "POST" and (match := _ITEM.fullmatch(path)) and match[2]:
        return "cancel"
    if method in ("GET", "POST"):
        return "read" if method == "GET" else "submit"
    raise ValueError


class _Handler(probe_api._Handler):
    _allow_frames = False

    def _operation(self):
        return _permission(self.command, self.path)

    def _route(self, body):
        owner = self.server.owner
        if self.command == "GET" and self.path == BASE + "/policy" and not body:
            return 200, owner.describe()
        if self.command == "POST" and self.path == BASE:
            row = owner.request(
                json.loads(body.decode("utf-8"), object_pairs_hook=probe_api._unique)
            )
        else:
            match = _ITEM.fullmatch(self.path)
            if not match or body or self.command != ("POST" if match[2] else "GET"):
                raise ValueError
            row = owner.read(match[1], cancel=bool(match[2]))
        return (202 if row.state in probe_store.ACTIVE else 200), {
            "request_id": owner.receipt.request_id,
            "state": row.state,
            "dispatch_possible": bool(row.charged),
            "reconciliation_required": row.state in probe_store.UNCERTAIN,
            "retry_allowed": False,
        }


@dataclass(frozen=True, slots=True)
class Channel:
    endpoint: Endpoint
    receipt: rehearsal.Receipt

    def _call(self, method, path, body=None):
        return probe_api._exchange(
            self.endpoint, method, path, body, "application/json", _permission(method, path)
        )

    def policy(self):
        return self._call("GET", BASE + "/policy")

    def submit(self):
        data = json.dumps(self.receipt.request(), separators=(",", ":")).encode("ascii")
        return self._call("POST", BASE, data)

    def status(self):
        return self._call("GET", BASE + "/" + self.receipt.request_id)

    def cancel(self):
        return self._call("POST", BASE + "/" + self.receipt.request_id + "/cancel")


@contextmanager
def serve(root, operator, supervisor, *, previous=None):
    """For trusted local diagnostics only. A receipt can reopen status, never execution."""
    with _serve(root, operator, supervisor, previous=previous) as (channel, _):
        yield channel


@contextmanager
def _serve(root, operator, supervisor, *, previous=None):
    with (
        probe_api._listener_slot() as caller,
        rehearsal.supervise(root, operator, supervisor, previous=previous) as owner,
        probe_api._listen(caller, owner, _Handler, owner.permits_actions) as (endpoint, access),
    ):
        owner.access = access
        yield Channel(endpoint, owner.receipt), owner


def _check(ok):
    if not ok:
        raise ValueError("Rehearsal did not complete.")


@contextmanager
def _disposable_accounts():
    with rehearsal._disposable_workspace() as workspace, ExitStack() as sessions:
        root = workspace.root
        password = secrets.token_urlsafe(27)
        probe_accounts.initialize(root, "demo-admin", password)
        admin = probe_accounts.login(root, "demo-admin", password)
        try:
            roles = []
            for role in ("operator", "supervisor"):
                alias = "demo-" + role
                secret = secrets.token_urlsafe(27)
                probe_accounts.provision(root, admin, alias, role, secret)
                session = probe_accounts.login(root, alias, secret)
                sessions.callback(probe_accounts.logout, session)
                roles.append(session)
        finally:
            probe_accounts.logout(admin)
        yield workspace, *roles


def self_check():
    """Short-lived loopback, disposable credentials and no retained inspection state."""
    with _disposable_accounts() as (workspace, operator, supervisor):
        root = workspace.root
        with _serve(root, operator, supervisor) as (channel, owner):
            workspace.remember_files(channel.receipt.request_id)
            code, limits = channel.policy()
            _check(
                code == 200
                and limits
                == {"source": "synthetic", "inference_executed": False, **rehearsal.policy()}
            )
            start = time.monotonic()
            _check(channel.submit()[0] == 202)
            while time.monotonic() - start < 12:
                code, report = channel.status()
                if code != 202:
                    break
                time.sleep(0.025)
            _check(code == 200 and report["state"] == "succeeded" and report["dispatch_possible"])
            elapsed = round((time.monotonic() - start) * 1000)
            _check(channel.submit() == (200, report) and channel.cancel() == (200, report))
            usage = asdict(owner.usage)
            receipt = channel.receipt
        with serve(root, operator, supervisor, previous=receipt) as review:
            _check(review.endpoint.submit_token is None and review.endpoint.cancel_token is None)
            _check(review.status() == (200, report))
        return {
            **limits,
            "state": "succeeded",
            "reopened_status_only": True,
            "duplicate_preserved": True,
            "observed_round_trip_ms": elapsed,
            "worker_observed": usage,
        }


def main():
    try:
        print(json.dumps(self_check(), allow_nan=False))
        return 0
    except Exception:
        print(
            json.dumps(
                {"source": "synthetic", "state": "check_failed", "inference_executed": False}
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
