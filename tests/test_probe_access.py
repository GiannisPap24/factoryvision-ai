"""Short-lived, per-operation grants for disposable synthetic listeners."""

from threading import Event

import pytest
from test_probe_api import _AUTH, _CANCEL, _SUBMIT, _TOKEN, request
from test_probe_service import finished

from factoryvision import probe_api as api
from factoryvision.inference import probe_access as grants
from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker as worker
from factoryvision.inference.capture_probe import pattern_png


def journal(tmp_path):
    path = tmp_path / "synthetic.sqlite3"
    return path, store.initialize(path)


def test_status_grant_cannot_submit(tmp_path):
    with service.supervise(*journal(tmp_path)) as owner:
        assert request(owner, auth=_AUTH) == (403, {"error": "forbidden"})
        assert not owner.records()


def test_status_grant_cannot_cancel(tmp_path):
    with service.supervise(*journal(tmp_path)) as owner:
        reply = request(owner, "POST", "/v1/probes/1/cancel", b"", auth=_AUTH)
        assert reply == (403, {"error": "forbidden"})


def test_default_listener_issues_only_read_access(tmp_path):
    with api.serve(*journal(tmp_path)) as endpoint:
        assert endpoint.submit_token is None and endpoint.cancel_token is None


def test_run_issues_three_distinct_grants(tmp_path):
    with api.serve(*journal(tmp_path), scope=service.Scope(1, ("dim",))) as endpoint:
        assert len({endpoint.token, endpoint.submit_token, endpoint.cancel_token}) == 3
        assert endpoint.read_only().token == endpoint.token


def auth(token):
    return f"Authorization: Bearer {token}\r\n"


def access():
    return grants.ListenerAccess(api.Endpoint(50000, _TOKEN, _SUBMIT, _CANCEL))


@pytest.mark.parametrize(
    ("method", "path", "body", "mime", "token"),
    [
        ("GET", "/v1/probes", b"", "application/json", _SUBMIT),
        ("GET", "/v1/probes/1", b"", "application/json", _CANCEL),
        ("POST", "/v1/probes", b'{"slot":1,"condition":"dim"}', "application/json", _CANCEL),
        ("POST", "/v1/probes/1/cancel", b"", "application/json", _SUBMIT),
        ("POST", "/v1/probes/1/frames/dim", pattern_png("dim"), "image/png", _TOKEN),
        ("POST", "/v1/probes/1/frames/dim", pattern_png("dim"), "image/png", _CANCEL),
    ],
)
def test_wrong_permission_refused_before_owner_access(method, path, body, mime, token):
    assert request(None, method, path, body, auth=auth(token), mime=mime) == (
        403,
        {"error": "forbidden"},
    )


@pytest.mark.parametrize("secret", [None, "", "z" * 64, "a" * 63, "a" * 65, " ", 32])
def test_bad_issue_is_rejected_without_printing_secrets(secret):
    with pytest.raises(ValueError, match="^Invalid local grant[.]$"):
        grants.ListenerAccess(api.Endpoint(50000, secret))


def test_duplicate_issuance_cannot_merge_permissions(monkeypatch):
    monkeypatch.setattr(grants.secrets, "token_hex", lambda size: "b" * 64)
    with pytest.raises(ValueError, match="^Duplicate local grant[.]$"):
        grants.issue(50000, actions=True)


def test_limited_view_has_no_write_secret_and_no_network_fallback(monkeypatch):
    endpoint, permissions = grants.issue(50000, actions=True)
    view = endpoint.read_only()
    assert view.port == endpoint.port and view.submit_token is view.cancel_token is None
    for secret in (endpoint.token, endpoint.submit_token, endpoint.cancel_token):
        assert len(secret) == 64 and secret not in repr(endpoint) + repr(permissions)
    attempted = []
    monkeypatch.setattr(api.HTTPConnection, "request", lambda *args: attempted.append(True))
    for route in ("/v1/probes", "/v1/probes/1/cancel", "/v1/probes/1/frames/dim"):
        with pytest.raises(service.Refused, match="forbidden"):
            api._call(view, "POST", route)
    assert not attempted


def test_grants_are_distinct_across_concurrent_listeners_and_closing_one_is_local(
    tmp_path, monkeypatch
):
    path2 = tmp_path / "second.sqlite3"
    pair2 = path2, store.initialize(path2)
    issued = []
    original = api.issue

    def capture(*args, **kwargs):
        endpoint, permissions = original(*args, **kwargs)
        issued.append(permissions)
        return endpoint, permissions

    monkeypatch.setattr(api, "issue", capture)
    pair1 = journal(tmp_path)
    scope = service.Scope(1, ("dim",))
    with api.serve(*pair1, scope=scope) as one:
        with api.serve(*pair2, scope=scope) as two:
            for field, role in (
                ("token", "read"),
                ("submit_token", "submit"),
                ("cancel_token", "cancel"),
            ):
                first, second = getattr(one, field), getattr(two, field)
                assert first != second
                assert issued[0].authenticate(["Bearer " + first]) == role
                assert issued[1].authenticate(["Bearer " + first]) is None
                assert issued[0].authenticate(["Bearer " + second]) is None
        assert issued[0].active() and not issued[1].active()
    assert not issued[0].active()
    with api.serve(*pair1, scope=scope) as newer:
        for value in (one.token, one.submit_token, one.cancel_token):
            assert issued[2].authenticate(["Bearer " + value]) is None
            assert value not in (newer.token, newer.submit_token, newer.cancel_token)
    for path in tmp_path.iterdir():
        assert all(
            t.encode() not in path.read_bytes()
            for t in (one.token, one.submit_token, one.cancel_token)
        )


def test_grants_revoked_on_abnormal_exit(tmp_path, monkeypatch):
    revoked = []
    revoke = grants.ListenerAccess.revoke

    def observe(permissions):
        revoke(permissions)
        revoked.append(permissions)

    monkeypatch.setattr(grants.ListenerAccess, "revoke", observe)
    with pytest.raises(RuntimeError, match="stop"), api.serve(*journal(tmp_path)) as endpoint:
        raise RuntimeError("stop")
    assert len(revoked) == 1 and revoked[0].authenticate(["Bearer " + endpoint.token]) is None


@pytest.mark.parametrize(
    "flags",
    [
        {"standalone_owner": 1},
        {"standalone_owner": "yes"},
        {"standalone_owner": None},
        {"standalone_owner": True, "scope": service.Scope()},
        {"standalone_owner": True, "checkpoint": "unused"},
        {"checkpoint": "unused"},
    ],
)
def test_standalone_access_cannot_override_a_scoped_grant(tmp_path, flags):
    path = tmp_path / "never-opened.sqlite3"
    with pytest.raises(service.Refused, match="forbidden"), api.serve(path, "0" * 32, **flags):
        pytest.fail("A mixed grant was issued")
    assert not list(tmp_path.iterdir())


def test_effective_scope_not_requested_scope_decides_which_keys_exist(tmp_path):
    pair = journal(tmp_path)
    with api.serve(*pair, scope=service.Scope(2, ("dim",))) as stale:
        assert stale.submit_token is stale.cancel_token is None
    with api.serve(*pair, scope=service.Scope()) as reader:
        assert reader.submit_token is reader.cancel_token is None
    with api.serve(*pair, standalone_owner=True) as owner:
        assert owner.submit_token and owner.cancel_token


@pytest.mark.parametrize("close", [False, True])
def test_permission_rechecked_after_body_before_reservation(tmp_path, monkeypatch, close):
    now = [0.0]
    monkeypatch.setattr(grants, "monotonic", lambda: now[0])
    permissions = access()
    original = api._Handler._receive

    def last_chunk(handler, size):
        chunk = original(handler, size)
        if chunk.endswith(b"}"):
            if close:
                permissions.revoke()
            else:
                now[0] = grants.LIFETIME_SECONDS
        return chunk

    monkeypatch.setattr(api._Handler, "_receive", last_chunk)
    with service.supervise(*journal(tmp_path)) as owner:
        assert request(owner, access=permissions) == (401, {"error": "unauthorized"})
        assert not owner.records()


def test_expiry_is_absolute_for_all_actions_and_never_renews_on_use(monkeypatch):
    now = [10.0]
    monkeypatch.setattr(grants, "monotonic", lambda: now[0])
    permissions = access()
    assert grants.LIFETIME_SECONDS == 120
    now[0] = 129.999
    for token, role in zip((_TOKEN, _SUBMIT, _CANCEL), ("read", "submit", "cancel"), strict=True):
        assert permissions.authenticate(["Bearer " + token]) == role
    now[0] = 130.0
    for token in (_TOKEN, _SUBMIT, _CANCEL):
        assert request(None, auth=auth(token), access=permissions) == (
            401,
            {"error": "unauthorized"},
        )


def test_status_and_submission_permissions_cannot_cancel_active_work(tmp_path, monkeypatch):
    started = Event()

    def hold(condition, cancel, charge, *, deadline):
        assert charge()
        started.set()
        assert cancel.wait(5)
        return worker.Outcome("cancelled")

    monkeypatch.setattr(worker, "run", hold)
    permissions = access()
    route = "/v1/probes/1/cancel"
    with service.supervise(*journal(tmp_path), scope=service.Scope(1, ("dim",))) as owner:
        assert request(owner, auth=auth(_SUBMIT), access=permissions)[0] == 202
        assert started.wait(5)
        for token in (_TOKEN, _SUBMIT):
            assert (
                request(owner, "POST", route, b"", auth=auth(token), access=permissions)[0] == 403
            )
            assert owner.status(1).state == "dispatched"
        assert request(owner, "POST", route, b"", auth=auth(_CANCEL), access=permissions)[0] == 202
        assert finished(owner) == store.Record(1, "dim", "cancelled", 1)
        assert (
            request(owner, "GET", "/v1/probes/1", b"", auth=_AUTH, access=permissions)[1]["state"]
            == "cancelled"
        )
        assert request(owner, auth=auth(_SUBMIT), access=permissions)[1]["state"] == "cancelled"
        assert len(owner.records()) == 1
