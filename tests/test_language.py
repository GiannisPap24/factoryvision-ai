"""Language switching is a presentation action. Exercise the real session with fixtures."""

from types import SimpleNamespace

import pytest
from test_app import app as app
from test_app import batch_open, encoded, run_button
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_launch_readiness import PAGES
from test_launch_readiness import source_app as source_app
from test_review_app import button

from factoryvision.app import inspection_login, language, lot_recurrence_ui, root_cause_ui, trace_ui
from factoryvision.demo import build_demo
from factoryvision.inference import review


def switch(at, code):
    at.segmented_control("fv_change_language").set_value(code).run()
    assert not at.exception
    assert at.session_state[language.KEY] == code


@pytest.mark.parametrize("page", PAGES)
def test_language_does_not_navigate(source_app, page):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value(page).run()
    title = at.title[0].value
    switch(at, "el")
    assert at.selectbox("workspace_page").value == page
    assert at.title[0].value == language.translate(title) != title
    assert "Επιθεώρηση" in at.selectbox("workspace_page").options
    switch(at, "en")
    assert at.selectbox("workspace_page").value == page
    assert at.title[0].value == title


def test_inspect_keeps_frame_and_permission(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    payload = build_demo().images[0]
    at.file_uploader[0].set_value(("synthetic.png", payload, "image/png")).run()
    at.checkbox("cashew_ack").check().run()
    digest = at.session_state["input_digest"]
    for locale, run in [("el", "Εκτέλεση επιθεώρησης"), ("en", "Run inspection")]:
        switch(at, locale)
        assert at.file_uploader[0].value.getvalue() == payload
        assert at.session_state["input_digest"] == digest
        assert at.checkbox("cashew_ack").value
        assert button(at, run).disabled
        assert at.radio("inspect_source").value == "Upload"


def test_reports_keep_selection_and_scenario(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Statistics").run()
    for toggle in at.toggle:
        if "cost" in toggle.label.lower():
            toggle.set_value(True).run()
            break
    field = next(n for n in at.number_input if n.label == "Items per shift")
    field.set_value(1240).run()
    switch(at, "el")
    assert at.radio("fv_reports_area").value == "Statistics"
    assert at.number_input(field.key).value == 1240
    switch(at, "en")
    assert at.number_input(field.key).value == 1240


def test_unsaved_notes_and_export_bytes(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    decision = next(s for s in at.selectbox if s.label == "Human decision")
    note = next(s for s in at.text_area if s.label == "Review note (optional)")
    original = review.json_bytes(at.session_state["fv_review_demo_bundle"].records)
    decision.set_value(review.Decision.NEEDS_FURTHER_REVIEW).run()
    draft = "Έλεγχος ακμής · Manual"
    at.text_area(note.key).set_value(draft).run()
    switch(at, "el")
    assert at.text_area(note.key).value == draft
    assert at.selectbox(decision.key).value == review.Decision.NEEDS_FURTHER_REVIEW
    assert review.json_bytes(at.session_state["fv_review_demo_bundle"].records) == original
    button(at, "Αποθήκευση αξιολόγησης").click().run()
    bundle = at.session_state["fv_review_demo_bundle"]
    assert bundle.records[0].comment == draft
    saved = review.json_bytes(bundle.records)
    assert saved != original
    switch(at, "en")
    assert review.json_bytes(at.session_state["fv_review_demo_bundle"].records) == saved


def test_language_does_not_change_role_or_keep_a_session_after_logout(source_app, station):
    at, _ = source_app
    _, password = station
    at.run()
    sign_in(at, "admin", password)
    session = at.session_state[inspection_login._SESSION]
    switch(at, "el")
    assert at.session_state[inspection_login._SESSION] == session
    assert "workspace_page" not in at.session_state
    assert not at.file_uploader
    button(at, "Αποσύνδεση από τον σταθμό").click().run()
    assert at.title[0].value == "Σύνδεση στον σταθμό"
    assert inspection_login._SESSION not in at.session_state
    assert not at.table
    assert password not in repr(at.session_state.to_dict())
    switch(at, "en")
    assert at.title[0].value == "Station login"


def test_identifiers_are_literal_even_when_they_match_messages(monkeypatch):
    monkeypatch.setattr(language, "greek", lambda: True)
    codes = SimpleNamespace(
        product="Top",
        lot="Manual",
        serial="0007",
        view="Above",
        line="1.2",
        shift="Shift",
        station="Station",
        setup="Manual",
        source="Manual",
        category="Cashew",
        model="autoencoder",
        frame=(20, 30),
        size=(2, 3),
        artifact="a" * 64,
    )
    assert language.translate(lot_recurrence_ui._label(codes)).startswith(
        "Top · 1.2 / Station · Above · "
    )
    captured = []
    monkeypatch.setattr(trace_ui.st.target, "text", captured.append)
    trace_ui.describe(codes)
    for code in ("Top", "1.2", "Manual", "0007", "Above", "Shift", "Station"):
        assert code in captured[0]
    assert language.translate(language.message("**{}** · {}", "Χειριστής", "operator")).endswith(
        "· operator"
    )
    monkeypatch.setattr(root_cause_ui.st.target, "html", captured.append)
    root_cause_ui._table(
        "Production associations", ("Line", "Shift"), ["<tr><td>Manual</td><td>1.2</td></tr>"]
    )
    assert "Γραμμή" in captured[-1] and "<td>Manual</td><td>1.2</td>" in captured[-1]


def test_cause_attribution_translates_role_but_preserves_account(monkeypatch):
    revision = SimpleNamespace(
        actor="operator",
        role="supervisor",
        stamp=0,
        finding=SimpleNamespace(basis="Visual observation"),
    )
    monkeypatch.setattr(language, "greek", lambda: False)
    assert root_cause_ui._attribution(revision) == (
        "Visual observation · operator (supervisor) · 1970-01-01 00:00:00 UTC"
    )
    monkeypatch.setattr(language, "greek", lambda: True)
    assert language.translate(root_cause_ui._attribution(revision)) == (
        "Οπτική παρατήρηση · operator (Επόπτης) · 1970-01-01 00:00:00 UTC"
    )
    revision.actor = None
    assert "Τοπικός κάτοχος" in root_cause_ui._attribution(revision)


def test_catalog_and_localized_measurements():
    for source, target in language.GREEK.items():
        assert source.strip() == source and target.strip()
        assert "{}{}" not in source and source.count("{}") == target.count("{}")
        if "{}" in source:
            fields = ["FV" + str(i) for i in range(source.count("{}"))]
            assert language.translate(source.format(*fields)) == target.format(*fields)
    assert language.translate("1,234.50") == "1.234,50"
    assert language.translate("12,345") == "12.345"
    assert language.translate("**Expected error cost per shift · €119.60**").endswith("119,60 €**")
    assert language.translate("[Overview](#overview)") == "[Επισκόπηση](#overview)"
    assert (
        language.markup('<div aria-label="Input brightness" style="width:1.5%">42.50</div>')
        == '<div aria-label="Φωτεινότητα εισόδου" style="width:1.5%">42,50</div>'
    )
    row = {"Product": "Manual", "Note": "Review", "Shift": "1.0", "Decision": "NOT_REVIEWED"}
    assert list(language.table([row])[0].values()) == [
        "Manual",
        "Review",
        "1.0",
        "Χωρίς αξιολόγηση",
    ]


def test_batch_switch_preserves_evidence_and_never_reruns(app, monkeypatch):
    at, engine = batch_open(app, monkeypatch, [encoded(), b"invalid", encoded(color=150)])
    at.checkbox[0].check().run()
    run_button(at).click().run()
    assert not at.exception
    original = at.session_state["batch_exports"]
    at.selectbox("batch_detail").set_value("Image 003").run()
    monkeypatch.setattr(engine, "inspect", lambda *_: pytest.fail("Unexpected inspection"))
    for locale in ("el", "en"):
        switch(at, locale)
        assert at.selectbox("batch_detail").value == "Image 003"
        assert at.session_state["batch_exports"] is original
        if locale == "el":
            assert any(
                "Πριν αλλάξεις χώρο" in w.value and "Αποθήκευσε" in w.value for w in at.warning
            )
