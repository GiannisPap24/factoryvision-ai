"""Exercise the whole menu, public source handoff, role filter and downloads."""

import json

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_manager_ui import open_task
from test_dataset_sources_ui import PRIMARY, SECOND
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import dataset_eligibility_ui as ui
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.domain import dataset_eligibility as evidence

PDF = "Download report (PDF)"
JSON = "Download report (JSON)"


def headings(at):
    assert not at.exception
    return [e.label for e in at.expander if e.label[:2].isdigit()]


def test_navigate_all_ten_steps_with_no_practice_evidence_transfer(source_app):
    at, _ = source_app
    open_task(at, panel.SOURCES)
    assert len(panel.STEPS) == 10 and len(at.selectbox(panel.TASK).options) == 16
    assert panel.LAB not in panel.STEPS
    assert panel.TRAINING not in panel.STEPS
    for step, task in enumerate(panel.STEPS, 1):
        at.selectbox(panel.TASK).set_value(task).run()
        assert not at.exception and at.selectbox(panel.TASK).value == task
        assert any(c.value.startswith(f"Step {step} of 10 · {task} ·") for c in at.caption)
        if task == panel.BULK:
            button(at, "Import into practice session").click().run()
    assert len(headings(at)) == 14 and buttons(at) == [PDF, JSON]
    assert not at.file_uploader and not at.camera_input
    assert all(
        k == panel.TASK or k.startswith(ui.PREFIX)
        for k in at.session_state.to_dict()
        if k.startswith(panel.PREFIX)
    )
    assert any("5F-B blocked" in w.value for w in at.warning)


def test_handoff_both_ways_never_transfers_comparison_or_hidden_records(source_app):
    at, _ = source_app
    open_task(at, panel.SOURCES)
    at.selectbox(PRIMARY).set_value("scratchv2").run()
    at.selectbox(SECOND).set_value("chukyo").run()
    button(at, "Check primary source eligibility").click().run()
    assert not at.exception and at.selectbox(ui.SOURCE).value == "scratchv2"
    assert PRIMARY not in at.session_state and SECOND not in at.session_state
    assert any("Registry screening only" in w.proto.body for w in at.get("html"))
    at.selectbox(ui.SOURCE).set_value("nattee").run()
    button(at, "Review this source in the registry").click().run()
    assert not at.exception and at.selectbox(PRIMARY).value == "nattee"
    assert at.selectbox(SECOND).value == "No comparison" and ui.SOURCE not in at.session_state


def test_role_never_hides_blockers_in_export_and_localization_is_stable(source_app, monkeypatch):
    collected = []

    def capture(root, payload):
        collected.append(payload)
        return lambda: payload

    monkeypatch.setattr(panel, "evidence_download", capture)
    at, _ = source_app
    open_task(at, panel.ELIGIBILITY)
    assert json.loads(collected[-1]) == evidence.report("fraunhofer", "development")
    at.selectbox(ui.SOURCE).set_value("chukyo").run()
    at.selectbox(ui.PURPOSE).set_value("independent_evaluation").run()
    at.selectbox(ui.ROLE).set_value("independent_reviewer").run()
    assert [s[:2] for s in headings(at)] == ["09", "10", "13", "14"]
    pdf, report = collected[-2:]
    assert pdf.startswith(b"%PDF") and json.loads(report) == evidence.report(
        "chukyo", "independent_evaluation"
    )
    switch(at, "el")
    assert len(headings(at)) == 4 and buttons(at) == [language.GREEK[PDF], language.GREEK[JSON]]
    assert collected[-1] == report and collected[-2] != pdf and collected[-2].startswith(b"%PDF")
    assert at.selectbox(ui.SOURCE).value == "chukyo"
    assert at.selectbox(ui.PURPOSE).value == "independent_evaluation"
    assert at.selectbox(ui.ROLE).value == "independent_reviewer"
    assert any("Βήμα 10 από 10" in w.value for w in at.caption)
    assert any("Και οι 14" in w.value for w in at.warning)
    labels = at.selectbox(ui.ROLE).options
    assert "Ανεξάρτητος αξιολογητής" in labels
    assert any("Προβολή 4 από 14" in w.value for w in at.caption)
    at.selectbox(ui.PURPOSE).set_value("calibration").run()
    assert at.selectbox(ui.ROLE).options == labels
    assert at.selectbox(ui.ROLE).value == "independent_reviewer"
    assert any("Προβολή 3 από 14" in w.value for w in at.caption)
    assert [s[:2] for s in headings(at)] == ["09", "10", "13"]
    assert json.loads(collected[-1]) == evidence.report("chukyo", "calibration")
    at.selectbox(ui.SOURCE).set_value("kolektor").run()
    assert json.loads(collected[-1]) == evidence.report("kolektor", "calibration")
    assert "Chukyo" not in collected[-1].decode()
    at.selectbox(panel.TASK).set_value(panel.BUILD).run()
    assert not buttons(at) and not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())


def test_signout_withdraws_both_exports_and_operator_has_no_manager(
    source_app, station, monkeypatch
):
    at, _ = source_app
    _, password = station
    calls = []
    original = panel.evidence_download

    def track(root, payload):
        call = original(root, payload)
        calls.append(call)
        return call

    monkeypatch.setattr(panel, "evidence_download", track)
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.ELIGIBILITY)
    assert buttons(at) == [PDF, JSON] and all(call() for call in calls[-2:])
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith(panel.PREFIX) for k in at.session_state.to_dict())
    assert len(calls) >= 2 and not any(call() for call in calls[-2:])
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(w.key == panel.TASK for w in at.selectbox)
    assert PDF not in buttons(at) and JSON not in buttons(at)
