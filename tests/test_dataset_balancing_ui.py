"""Exercise the actual dataset task, protected export path and session lifecycle."""

import json

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_manager_ui import open_task
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import dataset_balancing_ui as ui
from factoryvision.app import dataset_import_ui as imports
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.inference import dataset_balancing as service
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import uploads
from factoryvision.inference.dataset_examples import SAMPLES

DOWNLOAD = "Download balance report (JSON)"


def exports(monkeypatch):
    collected = []

    def capture(root, payload):
        collected.append(json.loads(payload))
        return lambda: payload

    monkeypatch.setattr(panel, "evidence_download", capture)
    return collected


def charts(at):
    assert not at.exception
    result = [
        item.proto.body
        for item in at.get("html")
        if '<ol class="fv-balance-chart">' in item.proto.body
    ]
    assert len(result) == 4
    return result


def test_comparison_and_localized_download(source_app, monkeypatch):
    evidence = exports(monkeypatch)

    def forbidden(*args, **kwargs):
        pytest.fail("Balancing must never build a proposal or decode images")

    monkeypatch.setattr(ds, "build", forbidden)
    monkeypatch.setattr(ds, "candidate", forbidden)
    monkeypatch.setattr(uploads, "decode_upload", forbidden)
    at, _ = source_app
    open_task(at, panel.BALANCE)
    assert buttons(at) == [DOWNLOAD] and not at.camera_input and not at.file_uploader
    assert evidence[-1] == service.report()
    assert all(t in charts(at)[0] for t in ("Scratch", "50.87%", "66.67%", "Water stain", "Rare"))
    assert any("P01 · 3 views" in item.value for item in at.info)
    at.radio(ui.PREFIX + "method").set_value("Equal category shares").run()
    assert charts(at)[0].count("33.33%") == 3
    at.toggle(ui.PREFIX + "repeats").set_value(True).run()
    assert any("P01 · 7 views" in item.value for item in at.info)
    for title, axis in ui.AXES.items():
        at.radio(ui.PREFIX + "axis").set_value(title).run()
        assert not at.exception
        assert evidence[-1] == service.report(axis=axis, method="equal", repeats=True)
    switch(at, "el")
    assert buttons(at) == [language.GREEK[DOWNLOAD]]
    assert "Σημάδι παραγωγής" in charts(at)[0] and "33,33%" in charts(at)[0]
    assert any("P01 · 7 λήψεις" in item.value for item in at.info)
    assert any("Αξιολόγηση · Πλάκες 4 · Λήψεις 7" in item.value for item in at.caption)
    assert evidence[-1] == service.report(axis="origin", method="equal", repeats=True)
    at.selectbox(panel.TASK).set_value(panel.LABELS).run()
    assert not at.exception and not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())


def test_unassigned_counts_and_reset(source_app, monkeypatch):
    evidence = exports(monkeypatch)
    at, _ = source_app
    open_task(at, panel.BULK)
    assert not buttons(at)
    button(at, "Import into practice session").click().run()
    before = at.session_state[imports._LEDGER]
    key = imports._PREFIX + "inspect_counts"
    at.toggle(key).set_value(True).run()
    assert not at.exception and buttons(at) == [DOWNLOAD]
    assert evidence[-1] == service.imported(SAMPLES[:6])
    assert not any(r.key == ui.PREFIX + "axis" for r in at.radio)
    assert at.session_state[imports._LEDGER] == before
    button(at, "Check another batch").click().run()
    assert not buttons(at)
    button(at, "Import into practice session").click().run()
    at.toggle(key).set_value(True).run()
    assert evidence[-1] == service.imported(SAMPLES)
    switch(at, "el")
    assert any("εισαγόμενα παραδείγματα" in x.value for x in at.info)
    button(at, language.GREEK["Reset import practice"]).click().run()
    assert not at.exception and not buttons(at) and imports._LEDGER not in at.session_state


def test_supervisor_only_and_role_cleanup(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.BALANCE)
    at.toggle(ui.PREFIX + "repeats").set_value(True).run()
    assert buttons(at) == [DOWNLOAD]
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
    assert DOWNLOAD not in buttons(at)


def test_balance_controls_and_explanations_have_greek_labels():
    for text in (
        *ui.AXES,
        *ui.METHODS,
        *ui.VALUES.values(),
        *ui.ISSUES.values(),
        panel.BALANCE,
        "Check imported plate counts",
        DOWNLOAD,
    ):
        assert language.GREEK[text] != text
