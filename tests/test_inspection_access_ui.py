"""Synthetic inspection sign-in, permissions and handover in one browser session."""

import secrets

from test_app import app as app
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_app import run_button
from test_history_ui import enable, upload
from test_inspection_access import station as station
from test_launch_readiness import source_app as source_app
from test_probe_accounts_ui import _sign_in as probe_sign_in
from test_probe_client import offline_api as offline_api
from test_probe_verify_ui import site as site
from test_reporting import snapshot
from test_review_app import button, review_widget, save
from test_visual_store import add
from test_workbench_ui import fabricated_inspection_app as fabricated_inspection_app

from factoryvision.app import inspection_login as gate
from factoryvision.app import probe_login
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference import probe_accounts


def labels(at):
    assert not at.exception
    return {b.label for b in at.button}


def sign_in(at, role, password):
    at.text_input(key=gate._ALIAS).set_value("shift-" + role)
    at.text_input(key=gate._PASSWORD).set_value(password)
    button(at, "Sign in").click().run()
    assert not at.exception
    assert password not in repr(at.session_state.to_dict())


def test_administrator_cannot_enter_inspections(source_app, station, tmp_path):
    users, password = station
    at, _ = source_app
    assert labels(at.run()) == {"Sign in"}
    sign_in(at, "admin", secrets.token_urlsafe())
    assert at.error and labels(at) == {"Sign in"}
    sign_in(at, "admin", password)
    assert "Add account" in labels(at) and "Reports" not in labels(at)
    assert not at.file_uploader and not at.get("download_button")
    at.toggle[0].set_value(True).run()
    assert len(at.table) == 2 and not at.exception
    for secret in [secrets.token_urlsafe(), password]:
        at.text_input(key="fv_access_new").set_value("fresh-id")
        at.text_input(key="fv_access_secret").set_value(password)
        at.text_input(key="fv_access_confirm").set_value(secret)
        button(at, "Add account").click().run()
        assert bool(at.error) == (secret != password)
        assert password not in repr(at.session_state.to_dict())
    assert ("fresh-id", "reader", True) in access.roster(tmp_path, users["administrator"])
    review_widget(at, "selectbox", "Action").set_value("Disable account").run()
    review_widget(at, "selectbox", "Account to update").set_value("fresh-id").run()
    button(at, "Disable account").click().run()
    assert not at.exception and ("fresh-id", "reader", False) in access.roster(
        tmp_path, users["administrator"]
    )
    review_widget(at, "selectbox", "Action").set_value("Replace access").run()
    review_widget(at, "selectbox", "Account to update").set_value("shift-supervisor").run()
    assert review_widget(at, "selectbox", "Inspection role").value == "supervisor"
    button(at, "Sign out of station").click().run()
    assert labels(at) == {"Sign in"} and not at.table


def test_reader_operator_supervisor_and_live_disable(source_app, station, tmp_path):
    at, _ = source_app
    users, password = station
    with access.bind(tmp_path, users["operator"]):
        history.append(tmp_path, history.from_batch(snapshot()))
        key = add(tmp_path)
    at.run()
    for role in ("reader", "operator", "supervisor"):
        sign_in(at, role, password)
        if role == "reader":
            assert "Inspect" not in labels(at)
        else:
            button(at, "Reports").click().run()
        button(at, "Open local history").click().run()
        review_widget(at, "toggle", "Open visual memory").set_value(True).run()
        assert any(key in item.value for item in at.text)
        assert ("Enable saving this session" in labels(at)) == (role != "reader")
        for control in ("Prepare history files", "Pin as reference", "Delete case"):
            assert (control in labels(at)) == (role == "supervisor")
        assert any(t.label == "Manage follow-up" for t in at.toggle) == (role == "supervisor")
        assert any(e.label == "Delete saved history" for e in at.expander) == (role == "supervisor")
        if role == "supervisor":
            button(at, "Prepare history files").click().run()
            assert len(at.get("download_button")) == 2
            access.disable(tmp_path, users["administrator"], "shift-supervisor")
            at.run()
            assert at.error
        else:
            button(at, "Sign out of station").click().run()
        assert labels(at) == {"Sign in"}
        assert key not in repr(at.session_state.to_dict())
        assert not at.get("download_button") and not at.image and not at.table


def test_handover_purges_actual_review_and_upload(fabricated_inspection_app, station, tmp_path):
    at, calls = fabricated_inspection_app
    users, password = station
    at.run()
    for role in ("operator", "supervisor"):
        sign_in(at, role, password)
        enable(at)
        upload(at, "Inspect")
        run_button(at).click().run()
        bundle = save(at, note="Synthetic shift observation")
        assert bundle.records[0].comment == "Synthetic shift observation"
        assert len(at.get("download_button")) == (2 if role == "supervisor" else 0)
        button(at, "Sign out of station").click().run()
        state = at.session_state.to_dict()
        assert labels(at) == {"Sign in"} and not at.image and not at.file_uploader
        assert "Synthetic shift observation" not in repr(state)
        assert "results" not in state and "fv_history_mode" not in state
        assert "fv_review_single_bundle" not in state and "request_identity" not in state
    assert len(calls) == 2
    with access.bind(tmp_path, users["reader"]):
        assert history.browse(tmp_path).count == 2


def test_station_and_diagnostics_are_independent(site, station):
    at, root, _, _ = site
    _, password = station
    other = secrets.token_urlsafe(27)
    probe_accounts.initialize(root, "lab-admin", other)
    sign_in(at.run(), "operator", password)
    button(at, "Demo").click().run()
    probe_sign_in(at, "lab-admin", other)
    assert {"Sign out", "Sign out of station", "Add account"} <= labels(at)
    button(at, "Sign out").click().run()
    assert {"Sign out of station", "Sign in"} <= labels(at)
    assert probe_login._SESSION not in at.session_state and gate._SESSION in at.session_state
    probe_sign_in(at, "lab-admin", other)
    button(at, "Sign out of station").click().run()
    assert labels(at) == {"Sign in"}
    assert probe_login._SESSION not in at.session_state and gate._SESSION not in at.session_state


def test_revoke_during_work_discards_late_result(
    fabricated_inspection_app, station, tmp_path, monkeypatch
):
    from factoryvision.inference.service import InspectionService

    at, calls = fabricated_inspection_app
    users, password = station
    original = InspectionService.inspect_many

    def late(engine, *args):
        result = original(engine, *args)
        access.disable(tmp_path, users["administrator"], "shift-operator")
        return result

    monkeypatch.setattr(InspectionService, "inspect_many", late)
    sign_in(at.run(), "operator", password)
    upload(at, "Inspect")
    run_button(at).click().run()
    assert calls and labels(at) == {"Sign in"}
    assert "results" not in at.session_state and not at.image
