"""Streamlit session isolation for the local synthetic diagnostics accounts."""

import secrets

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_client import offline_api as offline_api
from test_probe_client import submissions
from test_probe_ui import settle
from test_probe_verify_ui import _demo, _record, _text
from test_probe_verify_ui import site as site
from test_review_app import button

from factoryvision.app import probe_login, probe_ui
from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_audit as audit


def _labels(at):
    assert not at.exception
    return {b.label for b in at.button}


def _sign_in(at, alias, password):
    at.text_input(key="fv_probe_alias").set_value(alias)
    at.text_input(key=probe_login._PASSWORD).set_value(password)
    button(at, "Sign in").click().run()
    assert not at.exception and password not in _text(at)
    assert password not in repr(at.session_state.to_dict())


@pytest.fixture
def shared(site):
    at, root, _, _ = site
    password = secrets.token_urlsafe(24)
    accounts.initialize(root, "owner", password)
    admin = accounts.login(root, "owner", password)
    for role in ("operator", "supervisor"):
        accounts.provision(root, admin, role, role, password)
    _demo(at)
    return at, root, admin, password


def test_sign_in_required_and_cleared_on_navigation(shared, offline_api):
    at, root, admin, password = shared
    assert "Sign in" in _labels(at)
    assert not {
        "Capture diagnostics",
        "Verify history",
        "Compare history",
        "Add account",
    } & _labels(at)
    _sign_in(at, "operator", secrets.token_urlsafe(24))
    assert "Sign-in unavailable" in _text(at) and not offline_api
    _sign_in(at, "operator", password)
    assert "Capture diagnostics" in _labels(at) and "Verify history" not in _labels(at)
    token = at.session_state[probe_login._SESSION]
    button(at, "Overview").click().run()
    assert not at.exception and probe_login._SESSION not in at.session_state
    with pytest.raises(accounts.Denied):
        accounts.identity(root, token)


def test_admin_creates_and_disables_without_diagnostic_access(shared, offline_api):
    at, root, admin, password = shared
    _sign_in(at, "owner", password)
    assert not {"Capture diagnostics", "Verify history", "Run checks", "Compare history"} & _labels(
        at
    )
    assert "Add account" in _labels(at)
    temp = secrets.token_urlsafe(24)
    at.text_input(key="fv_probe_new_alias").set_value("worker-2")
    at.text_input(key=probe_login._NEW).set_value(temp)
    at.text_input(key=probe_login._CONFIRM).set_value(temp)
    button(at, "Add account").click().run()
    assert not at.exception and "Account saved" in _text(at)
    assert temp not in repr(at.session_state.to_dict())
    active = accounts.login(root, "worker-2", temp)
    next(s for s in at.selectbox if s.label == "Account action").set_value("Disable account").run()
    next(s for s in at.selectbox if s.label == "Manage account").set_value("worker-2").run()
    button(at, "Disable account").click().run()
    assert "Account disabled" in _text(at) and not offline_api
    with pytest.raises(accounts.Denied):
        accounts.identity(root, active)
    button(at, "Sign out").click().run()
    assert "Sign in" in _labels(at) and not at.table


def test_back_to_demo_keeps_login_until_sign_out(shared, offline_api, monkeypatch):
    monkeypatch.delenv(audit.ENVIRONMENT)
    at, root, _, password = shared
    _sign_in(at, "operator", password)
    active = at.session_state[probe_login._SESSION]
    button(at, "Capture diagnostics").click().run()
    assert not settle(at).blocked
    button(at, "Back to demo").click().run()
    assert "Capture diagnostics" in _labels(at) and "Session ended" not in _text(at)
    assert (
        probe_ui._JOB not in at.session_state and accounts.identity(root, active)[1] == "operator"
    )
    button(at, "Sign out").click().run()
    assert "Sign in" in _labels(at) and submissions(offline_api) == 0
    with pytest.raises(accounts.Denied):
        accounts.identity(root, active)


def test_replace_access_changes_role_and_revokes_old_login(shared, offline_api):
    at, root, _, password = shared
    active = accounts.login(root, "operator", password)
    _sign_in(at, "owner", password)
    next(s for s in at.selectbox if s.label == "Account action").set_value("Replace access").run()
    next(s for s in at.selectbox if s.label == "Manage account").set_value("operator").run()
    temp = secrets.token_urlsafe(24)
    at.selectbox(key="fv_probe_role").set_value("supervisor")
    for key in (probe_login._NEW, probe_login._CONFIRM):
        at.text_input(key=key).set_value(temp)
    button(at, "Replace access").click().run()
    assert "Account saved" in _text(at) and not offline_api
    with pytest.raises(accounts.Denied):
        accounts.identity(root, active)
    assert accounts.identity(root, accounts.login(root, "operator", temp))[1] == "supervisor"


def test_operator_runs_then_loses_access_on_disable(shared, offline_api, monkeypatch):
    at, root, admin, password = shared
    monkeypatch.delenv(audit.ENVIRONMENT)
    _sign_in(at, "operator", password)
    button(at, "Capture diagnostics").click().run()
    assert not settle(at).blocked and "Verify history" not in _labels(at)
    button(at, "Run checks").click().run()
    assert len(settle(at).rows) == 5
    assert submissions(offline_api) == 5
    accounts.disable(root, admin, "operator")
    at.run()
    assert not at.exception and "Sign in" in _labels(at)
    assert not at.table and not at.get("download_button")
    assert probe_ui._JOB not in at.session_state and submissions(offline_api) == 5


@pytest.mark.parametrize("compare", [False, True])
def test_review_role_cannot_start_work(
    site, shared, offline_api, monkeypatch, tmp_path_factory, compare
):
    at, root, admin, password = shared
    _record(site)
    if compare:
        retained = tmp_path_factory.mktemp("owner-copy")
        (retained / audit.FILENAME).write_bytes((site[3] / audit.FILENAME).read_bytes())
        monkeypatch.setenv(audit.REFERENCE_ENVIRONMENT, str(retained))
    _sign_in(at, "supervisor", password)
    assert not {"Capture diagnostics", "Refresh log", "Run checks", "Add account"} & _labels(at)
    button(at, "Compare history" if compare else "Verify history").click().run()
    assert ("Exact match" if compare else "History consistent") in _text(at)
    assert not offline_api
    button(at, "Sign out").click().run()
    assert "Sign in" in _labels(at)
    assert "Last verification" not in _text(at)
    assert (
        probe_ui._COMPARISON not in at.session_state
        and probe_ui._VERIFICATION not in at.session_state
    )


def test_empty_local_review_never_creates_work(shared, offline_api, monkeypatch):
    at, root, admin, password = shared
    monkeypatch.delenv(audit.ENVIRONMENT)
    _sign_in(at, "supervisor", password)
    button(at, "Review local log").click().run()
    assert "No local requests" in _text(at) and not offline_api
    assert "Capture diagnostics" not in _labels(at)
