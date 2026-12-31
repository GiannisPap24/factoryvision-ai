"""Report controls follow the visible case, language and live inspection identity."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_manual_inspection import add
from test_review_app import button
from test_root_cause_ui import reports
from test_surface_analytics import triple
from test_surface_annotation import annotated

from factoryvision.app import surface_report
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as store


def consent(at):
    assert not at.exception
    return [w for w in at.checkbox if (w.key or "").startswith("manual_report_consent_")]


def downloads(at):
    return [w.label for w in at.get("download_button") if "PDF" in w.label]


def test_opt_in_and_revision_scope(source_app):
    at, engine = source_app
    add(engine.root)
    annotated(engine.root)
    triple(engine.root)
    current, old, other = store.cases(engine.root)
    reports(at)
    at.toggle("manual_open").set_value(True).run()
    assert at.selectbox("manual_selection").value == current.key
    ref = surface_report.reference(current)
    assert any(ref in w.value for w in at.text)
    assert not downloads(at)
    consent(at)[0].check().run()
    assert downloads(at) == ["Download draft PDF"]
    switch(at, "el")
    assert not downloads(at)
    assert any("Κωδικός αναφοράς" in w.value and ref in w.value for w in at.text)
    consent(at)[0].check().run()
    assert downloads(at) == ["Λήψη προσχεδίου PDF"]
    at.selectbox("manual_selection").set_value(old.key).run()
    assert not downloads(at) and not consent(at)[0].value
    at.selectbox("manual_selection").set_value(other.key).run()
    assert not downloads(at) and not consent(at)


def test_no_new_pdf_after_crop_expiry(source_app, monkeypatch):
    at, engine = source_app
    annotated(engine.root)
    (case,) = store.cases(engine.root)
    monkeypatch.setattr(store, "_now", lambda: case.saved + store.PHOTO)
    reports(at)
    at.toggle("manual_open").set_value(True).run()
    assert not downloads(at) and not consent(at)
    assert any("evidence window" in w.value for w in at.caption)


@pytest.mark.parametrize("role", ["reader", "operator", "supervisor"])
def test_supervisor_only_on_protected_station(source_app, station, tmp_path, role):
    at, _ = source_app
    users, password = station
    with access.bind(tmp_path, users["operator"]):
        triple(tmp_path, request_review=True)
    sign_in(at.run(), role, password)
    if role != "reader":
        button(at, "Reports").click().run()
    at.toggle("manual_open").set_value(True).run()
    assert bool(consent(at)) == (role == "supervisor")
    assert not downloads(at)
    if role == "supervisor":
        assert any("No second observation" in w.value for w in at.warning)
        consent(at)[0].check().run()
        assert downloads(at) == ["Download draft PDF"]
