"""Verify the rendered filters, role boundaries and exact scope of each analytics download."""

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

from factoryvision.app import dataset_allocation_ui as allocation_ui
from factoryvision.app import dataset_analytics_ui as ui
from factoryvision.app import dataset_import_ui as imports
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.domain.analytics import Filters
from factoryvision.inference import dataset_analytics as service
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import uploads
from factoryvision.inference.dataset_examples import SAMPLES

DOWNLOAD = "Download filtered analytics (JSON)"
RESET = "Reset analytics filters"


@pytest.fixture
def exports(monkeypatch):
    collected = []

    def capture(root, payload):
        data = json.loads(payload)
        if data.get("schema") == "fv-practice-analytics-v1":
            collected.append(data)
        return lambda: payload

    monkeypatch.setattr(panel, "evidence_download", capture)
    return collected


def markup(at):
    assert not at.exception
    return "".join(
        x.proto.body
        for x in at.get("html")
        if "fv-analytics-" in x.proto.body and not x.proto.body.startswith("<style>")
    )


def test_filters_drop_empty_results_and_reset_mounted_controls(source_app, exports, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("The dashboard must not decode images or create a dataset proposal.")

    for owner, key in ((ds, "build"), (ds, "candidate"), (uploads, "decode_upload")):
        monkeypatch.setattr(owner, key, forbidden)
    at, _ = source_app
    open_task(at, panel.ANALYTICS)
    assert at.selectbox(ui.PREFIX + "category").label == "Finding type"
    assert not at.file_uploader and not at.camera_input
    assert exports[-1] == service.example().report()
    assert buttons(at) == [DOWNLOAD] and button(at, RESET).disabled
    assert all(v in markup(at) for v in ("9 · 52.9%", "Distinct plates", "Variant of V15"))
    at.selectbox(ui.PREFIX + "source").set_value(102).run()
    assert exports[-1] == service.example().report(Filters(source=102))
    before = len(exports)
    at.selectbox(ui.PREFIX + "role").set_value(ds.CAL).run()
    assert not buttons(at) and not markup(at) and len(exports) == before
    assert any("No views match" in item.value for item in at.info)
    button(at, RESET).click().run()
    assert all(at.selectbox(ui.PREFIX + k).value == "" for k in ui.FIELDS)
    switch(at, "el")
    assert at.selectbox(ui.PREFIX + "category").label == "Τύπος ευρήματος"
    assert exports[-1] == service.example().report()
    assert button(at, language.GREEK[RESET]).disabled and buttons(at) == [language.GREEK[DOWNLOAD]]
    assert all(v in markup(at) for v in ("9 · 52,9%", "Παραλλαγή της V15", "Συνεδρίες λήψης"))
    assert any("Κοινοί κωδικοί · 7, 10" in item.value for item in at.info)


def test_combined_filters_after_language_switch_and_task_change(source_app, exports):
    at, _ = source_app
    open_task(at, panel.ANALYTICS)
    for k, v in (
        ("role", "Excluded"),
        ("source", 101),
        ("lot", "L05"),
        ("focus", "variants"),
        ("session", "S07"),
        ("category", "scratch"),
    ):
        at.selectbox(ui.PREFIX + k).set_value(v).run()
    switch(at, "el")
    assert exports[-1]["partial_groups"] == ["V15"]
    assert exports[-1]["totals"]["variant_views"] == 1
    assert [r["code"] for r in exports[-1]["rows"]] == ["V16"]
    assert "Ιστορική δοκιμή" in markup(at)
    button(at, language.GREEK[RESET]).click().run()
    switch(at, "en")
    assert exports[-1]["totals"]["views"] == 17
    at.selectbox(panel.TASK).set_value(panel.BALANCE).run()
    assert not any(key.startswith(ui.PREFIX) for key in at.session_state.to_dict())
    assert DOWNLOAD not in buttons(at)


def test_current_lock_only_without_mutating_the_plan(source_app, exports):
    at, _ = source_app
    open_task(at, panel.ALLOCATION)
    button(at, "Load a valid example").click().run()
    at.selectbox(allocation_ui.PREFIX + "V07").set_value(ds.DEV).run()
    button(at, "Lock practice plan").click().run()
    assert not exports
    lock = at.session_state[allocation_ui._LOCK]
    at.toggle(allocation_ui.PREFIX + "analytics").set_value(True).run()
    assert not at.exception and exports[-1] == service.locked(lock).report()
    assert exports[-1]["allocation_sha256"] == lock.digest
    at.selectbox(allocation_ui.PREFIX + "analytics_role").set_value(ds.EVAL).run()
    assert exports[-1]["totals"]["views"] == 2
    assert at.session_state[allocation_ui._LOCK] == lock
    assert any("Full locked plan" in item.value for item in at.markdown)
    assert buttons(at) == [DOWNLOAD, "Download locked practice plan (JSON)"]
    button(at, "Start a new allocation exercise").click().run()
    assert not buttons(at) and not markup(at)
    assert not any(
        k.startswith(allocation_ui.PREFIX + "analytics") for k in at.session_state.to_dict()
    )


def test_analytics_of_confirmed_import_has_no_fabricated_fields(source_app, exports):
    at, _ = source_app
    open_task(at, panel.BULK)
    button(at, "Import into practice session").click().run()
    ledger = at.session_state[imports._LEDGER]
    at.toggle(imports._PREFIX + "inspect_analytics").set_value(True).run()
    prefix = imports._PREFIX + "analytics_"
    assert exports[-1] == service.imported(SAMPLES[:6]).report()
    assert {s.key for s in at.selectbox if s.key.startswith(prefix)} == {
        prefix + k for k in ("category", "source", "focus")
    }
    assert markup(at).count("Unavailable") == 3
    assert any("Historical test groups Unavailable" in item.value for item in at.markdown)
    at.selectbox(prefix + "focus").set_value("label_review").run()
    switch(at, "el")
    assert exports[-1]["totals"]["views"] == 2 and markup(at).count("Μη διαθέσιμο") == 3
    assert at.session_state[imports._LEDGER] == ledger
    button(at, language.GREEK["Reset import practice"]).click().run()
    assert not buttons(at) and not markup(at)


def test_logout_clears_analytics_and_operator_never_sees_it(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.ANALYTICS)
    at.selectbox(ui.PREFIX + "source").set_value(101).run()
    assert buttons(at) == [DOWNLOAD]
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
    switch(at, "el")
    assert not any(r.key == panel.TASK for r in at.selectbox)
    assert not markup(at) and language.GREEK[DOWNLOAD] not in buttons(at)


def test_dashboard_vocabulary_available_in_greek():
    for text in (
        *ui.METRICS.values(),
        *ui.ISSUES.values(),
        *ui.FOCUS.values(),
        *ui.SCOPES.values(),
        *(word for pair in ui.FIELDS.values() for word in pair),
        panel.ANALYTICS,
        DOWNLOAD,
        RESET,
        "Show import analytics",
        "Show locked plan analytics",
    ):
        assert language.GREEK[text] != text
