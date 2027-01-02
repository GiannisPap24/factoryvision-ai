"""Aluminium evidence in the real 5K workspace with fictional pointers only."""

import json

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_manager_ui import open_task
from test_dataset_ui import add, start
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import aluminium_report as sheet
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.domain import aluminium_evidence as evidence
from factoryvision.domain import evidence_review as cashew
from factoryvision.inference import inspection_access as access

ROLE = "fv_dataset_aluminium_role"
USE = "fv_dataset_aluminium_use"
FILE = "fv_dataset_aluminium_file"
PDF = "Download report (PDF)"


def headings(at):
    assert not at.exception
    return [e.label for e in at.expander if e.label[:2].isdigit()]


def test_register_uses_all_roles_and_keeps_filter_across_languages(source_app):
    at, _ = source_app
    open_task(at, panel.ALUMINIUM)
    assert len(headings(at)) == 13 and len(at.selectbox(ROLE).options) == 9
    assert buttons(at) == [PDF] and not at.file_uploader and not at.camera_input
    assert any("Not cleared" in w.value for w in at.warning)
    at.selectbox(ROLE).set_value("custodian").run()
    assert [s[:2] for s in headings(at)] == ["01", "06", "07"]
    switch(at, "el")
    assert at.selectbox(panel.TASK).value == panel.ALUMINIUM
    assert at.selectbox(ROLE).value == "custodian"
    assert all("Υπεύθυνος συλλογής" in s for s in headings(at))
    assert buttons(at) == [language.GREEK[PDF]]
    assert any("1.296" in w.proto.body for w in at.get("html"))
    assert any("Προβολή 3 από 13" in w.value for w in at.markdown)
    assert any("Δεν έχει εγκριθεί" in w.value for w in at.warning)
    switch(at, "en")
    at.selectbox(ROLE).set_value("study_owner").run()
    assert headings(at) == ["08 · Prior exposure · Study owner"]
    assert any("Complete decision-maker roster" in w.value for w in at.markdown)
    at.radio("fv_reports_area").set_value("Statistics").run()
    assert not any(key.startswith(panel.PREFIX) for key in at.session_state.to_dict())


def test_reference_replacement_keeps_filter_and_withdraws_stale_pdf(source_app):
    at, _ = source_app
    open_task(at, panel.ALUMINIUM)
    at.selectbox(ROLE).set_value("custodian").run()
    at.toggle(USE).set_value(True).run()
    assert at.selectbox(ROLE).value == "custodian"
    assert not headings(at) and buttons(at) == ["Download blank template"]
    refs = evidence.template()
    refs["references"]["physical_plates"] = 987654321
    payload = json.dumps(refs).encode()

    def upload(data):
        at.file_uploader(FILE).set_value(("neutral.json", data, "application/json")).run()
        assert not at.exception and at.selectbox(ROLE).value == "custodian"

    upload(payload)
    assert PDF in buttons(at)
    assert [s[:2] for s in headings(at) if "Reference supplied" in s] == ["06"]
    assert all("987654321" not in w.value for w in [*at.markdown, *at.caption])
    switch(at, "el")
    assert any("Υπάρχει παραπομπή" in s for s in headings(at))
    switch(at, "en")
    for bad in (json.dumps(cashew.template()).encode(), b"{}", payload + b" " * evidence.MAX_BYTES):
        upload(bad)
        assert PDF not in buttons(at) and not headings(at)
        assert any("Cannot read these references" in w.value for w in at.warning)
    upload(payload)
    at.toggle(USE).set_value(False).run()
    assert not at.file_uploader and not any("Reference supplied" in s for s in headings(at))
    assert at.selectbox(ROLE).value == "custodian"
    at.selectbox(panel.TASK).set_value(panel.PRACTISE).run()
    assert not any(k.startswith("fv_dataset_aluminium") for k in at.session_state.to_dict())
    assert not buttons(at)


def test_switch_from_builder_discards_pending_study(source_app):
    at, _ = source_app
    start(at.run())
    add(at)
    assert at.session_state["fv_dataset_draft"][2]
    at.selectbox(panel.TASK).set_value(panel.ALUMINIUM).run()
    assert headings(at) and "fv_dataset_draft" not in at.session_state
    assert buttons(at) == [PDF] and not at.file_uploader
    at.selectbox(panel.TASK).set_value(panel.BUILD).run()
    assert not at.toggle("fv_dataset_open").value and not buttons(at)


def test_supervisor_logout_clears_filter_and_operator_has_no_access(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.ALUMINIUM)
    at.selectbox(ROLE).set_value("rights_holder").run()
    assert len(headings(at)) == 1 and buttons(at) == [PDF]
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith(panel.PREFIX) for k in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
    assert PDF not in buttons(at)


def test_download_rechecks_station_and_supervisor(tmp_path, station):
    sessions, _ = station
    supervisor = sessions["supervisor"]
    with access.bind(tmp_path, supervisor):
        deliver = panel.evidence_download(tmp_path, b"report")
    assert deliver() == b"report"
    access.logout(supervisor)
    assert deliver() == b""
    root = tmp_path / "new"
    root.mkdir()
    owner = panel.evidence_download(root, b"template")
    assert owner() == b"template"
    access.initialize(root, "new-admin", station[1])
    assert owner() == b""


@pytest.mark.parametrize("greek", [False, True])
def test_pdf_page_bounds_translation_scope_and_privacy(greek, monkeypatch):
    drawn = []
    original = sheet.Canvas.drawString

    def record(pdf, x, y, value):
        assert 32 <= y <= sheet.A4[1] - 32
        width = pdf.stringWidth(value)
        assert x >= 32 and x + width <= sheet.A4[0] - 32
        for page, previous_y, end, _ in drawn:
            if page == pdf.getPageNumber() and previous_y == y:
                assert end + 4 <= x
        drawn.append((pdf.getPageNumber(), y, x + width, value))
        return original(pdf, x, y, value)

    monkeypatch.setattr(sheet.Canvas, "drawString", record)
    template = evidence.template()
    template["references"] = dict.fromkeys(template["references"], 987654321)
    report = evidence.review(template)
    tr = language.GREEK.__getitem__ if greek else str
    for role in (sheet.ALL, *sheet.ROLES):
        drawn.clear()
        raw = sheet.render(report, role, greek=greek)
        assert raw.startswith(b"%PDF") and b"987654321" not in raw
        values = [value for _, _, _, value in drawn]
        assert "987654321" not in " ".join(values)
        pages = 4 if role == sheet.ALL else 1
        assert values.count(tr(sheet.NOTICE)) == pages
        assert values.count(tr("Reference supplied")) == len(sheet.rows(report, role, greek=greek))
        for i, (key, check) in enumerate(report["checks"].items(), 1):
            title = f"{i:02d}   {tr(sheet.TITLES[key])}"
            assert (title in values) == (role == sheet.ALL or check["owner"] == role)
    with pytest.raises(ValueError):
        sheet.render(report, "another", greek=greek)
