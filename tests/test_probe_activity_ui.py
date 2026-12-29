"""Role-gated timelines in Demo, using synthetic profiles only."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_accounts import create
from test_probe_accounts_ui import _sign_in
from test_probe_accounts_ui import shared as shared
from test_probe_activity import run
from test_probe_client import offline_api as offline_api
from test_probe_client import submissions
from test_probe_verify_ui import _record, _text
from test_probe_verify_ui import site as site
from test_review_app import button

from factoryvision.app import probe_ui
from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_client as client


def _show(at):
    at.toggle(key=probe_ui._ACTIVITY).set_value(True).run()
    assert not at.exception


def _words(at):
    assert not at.exception
    return _text(at) + " " + " ".join(m.value for m in at.markdown)


def _select(at, field, value):
    at.selectbox(key=probe_ui._ACTIVITY + "_" + field).set_value(value).run()
    assert not at.exception
    return _words(at)


@pytest.mark.parametrize("account", ["operator", "owner"])
def test_no_activity_browser_for_other_roles(shared, account):
    at, _, _, password = shared
    _sign_in(at, account, password)
    assert "Account activity" not in [w.label for w in at.toggle]


def test_two_operators_request_filters_and_no_leak_on_exit(shared, monkeypatch, offline_api):
    at, root, admin, password = shared
    monkeypatch.delenv(audit.ENVIRONMENT)
    first = accounts.login(root, "operator", password)
    second = create(root, admin, "operator", "second-user")
    run(root, first)
    run(root, second, "bright")
    _sign_in(at, "supervisor", password)
    assert "second-user" not in _words(at)
    button(at, "Review local log").click().run()
    _show(at)
    text = _words(at)
    assert "Local log reviewed" in text and "second-user · Operator" in text and "UTC" in text
    assert "Request 02 · Bright light · Measured" in text and "System ·" in text
    text = _select(at, "page", 2)
    assert "Request 01 · Dim light · Run requested" in text and "**Request 02 ·" not in text
    text = _select(at, "request", 1)
    assert "Local log reviewed" in text and "second-user" not in text
    text = _select(at, "actor", "second-user")
    assert "Request 02 · Bright light · Dispatch authorized" in text
    assert "Request 01 · Dim light" not in text and "Local log reviewed" not in text
    text = _select(at, "actor", "supervisor")
    assert "Local log reviewed" in text and "Run requested" not in text
    assert submissions(offline_api) == 2 and not at.get("download_button")
    button(at, "Sign out").click().run()
    assert "second-user" not in _words(at) and "Local log reviewed" not in _words(at)
    assert not any(key.startswith(probe_ui._ACTIVITY) for key in at.session_state.to_dict())
    _sign_in(at, "operator", password)
    assert "second-user" not in _words(at)


@pytest.mark.parametrize("compare", [False, True])
def test_preexisting_history_review_has_no_invented_operator(
    site, shared, compare, monkeypatch, tmp_path_factory
):
    at, root, admin, password = shared
    _record(site)
    if compare:
        copied = tmp_path_factory.mktemp("copy")
        (copied / audit.FILENAME).write_bytes((site[3] / audit.FILENAME).read_bytes())
        monkeypatch.setenv(audit.REFERENCE_ENVIRONMENT, str(copied))
    _sign_in(at, "supervisor", password)
    _show(at)
    assert "operator is unknown" in _words(at) and "No recorded account activity" in _words(at)
    button(at, "Compare history" if compare else "Verify history").click().run()
    text = _words(at)
    assert "supervisor · Supervisor" in text and "Consistent" in text
    assert ("Copy covers 3 of 3 events" if compare else "History verification") in text
    assert "Run requested" not in text
    accounts.disable(root, admin, "supervisor")
    at.run()
    assert not at.exception and "History verification" not in _words(at)
    assert "supervisor · Supervisor" not in _words(at)
    assert button(at, "Sign in")


def test_hidden_or_damaged_history_reveals_no_partial_results(shared, monkeypatch):
    at, root, _, password = shared
    monkeypatch.delenv(audit.ENVIRONMENT)
    _sign_in(at, "supervisor", password)
    _show(at)
    assert "No recorded account activity" in _words(at)
    button(at, "Review local log").click().run()
    assert "Local log reviewed" in _words(at)
    with accounts._database(root, write=True) as db:
        db.execute("UPDATE activity_head SET head=zeroblob(32)")
    at.run()
    assert "Activity unavailable" in _words(at)
    assert "Local log reviewed" not in _words(at)
    assert client.activity_history(root, None) is None
