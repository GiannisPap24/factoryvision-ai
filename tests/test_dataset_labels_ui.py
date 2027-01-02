"""Synthetic mapping, current filters and a separate, short-lived imported view."""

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

from factoryvision.app import dataset_import_ui as imports
from factoryvision.app import dataset_labels_ui as ui
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_import as bulk
from factoryvision.inference import dataset_labels as labels
from factoryvision.inference import uploads
from factoryvision.inference.dataset_examples import SAMPLES

DOWNLOAD = "Download label mapping (JSON)"


def listing(at):
    assert not at.exception
    return next(
        x.proto.body for x in at.get("html") if '<ol class="fv-label-rows">' in x.proto.body
    )


def choose(at, code):
    next(s for s in at.selectbox if s.key and "_labels_view_" in s.key).set_value(code).run()
    assert not at.exception


def capture_reports(monkeypatch):
    exports = []

    def capture(root, payload):
        exports.append(json.loads(payload))
        return lambda: payload

    monkeypatch.setattr(panel, "evidence_download", capture)
    return exports


def test_mapping_filters_export_and_original_text(source_app, monkeypatch):
    exports = capture_reports(monkeypatch)

    def forbidden(*args, **kwargs):
        pytest.fail("A label exercise may never open images or change a study")

    monkeypatch.setattr(ds, "build", forbidden)
    monkeypatch.setattr(ds, "candidate", forbidden)
    monkeypatch.setattr(uploads, "decode_upload", forbidden)
    at, _ = source_app
    open_task(at, panel.LABELS)
    assert buttons(at) == [DOWNLOAD] and not at.file_uploader and not at.camera_input
    assert exports[-1] == labels.report()
    assert "SC · Surface scratch" in listing(at) and "SC · Surface contamination" in listing(at)
    choose(at, "FV-08")
    assert any("conflicts" in info.value for info in at.info)
    assert any("explicitly listed" in x.value for x in at.caption)
    at.selectbox(ui.PREFIX + "source").set_value(101).run()
    at.toggle(ui.PREFIX + "review").set_value(True).run()
    choose(at, "FV-09")
    assert exports[-1] == labels.report(source=101, review_only=True)
    assert "FV-01" not in listing(at) and "FV-09" in listing(at)
    assert any("unknown code" in info.value for info in at.info)
    switch(at, "el")
    assert buttons(at) == [language.GREEK[DOWNLOAD]]
    assert "X9 · Unlisted pattern" in listing(at) and "Πολλαπλά ευρήματα" in listing(at)
    assert any("άγνωστου κωδικού" in info.value for info in at.info)
    assert exports[-1] == labels.report(source=101, review_only=True)
    at.selectbox(ui.PREFIX + "source").set_value(102).run()
    assert "FV-09" not in listing(at) and "FV-12" in listing(at)
    choose(at, "FV-12")
    assert any("LN · Scratch line → Γρατζουνιά" in item.value for item in at.text)
    assert any("MK · Possible mark → Χωρίς αντιστοίχιση" in item.value for item in at.text)
    assert exports[-1] == labels.report(source=102, review_only=True)
    choose(at, "FV-11")
    assert any("δεν έχει ετικέτα" in i.value for i in at.info)
    assert not at.text or not any("Scratch line" in item.value for item in at.text)
    at.selectbox(panel.TASK).set_value(panel.SOURCES).run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())


def test_inline_uses_confirmed_subset_only_and_clears_on_reset(source_app, monkeypatch):
    exports = capture_reports(monkeypatch)
    at, _ = source_app
    open_task(at, panel.BULK)
    assert not at.get("download_button")
    button(at, "Import into practice session").click().run()
    old = at.session_state[imports._LEDGER]
    prefix = imports._PREFIX + "labels_"
    at.toggle(imports._PREFIX + "inspect_labels").set_value(True).run()
    assert "FV-07" not in listing(at) and "FV-06" in listing(at)
    assert exports[-1] == labels.report(SAMPLES[:6])
    at.toggle(prefix + "review").set_value(True).run()
    assert exports[-1] == labels.report(SAMPLES[:6], review_only=True)
    assert "FV-01" not in listing(at)
    assert at.session_state[imports._LEDGER] == old
    button(at, "Check another batch").click().run()
    assert not at.exception and not buttons(at)
    assert not any(key.startswith(prefix) for key in at.session_state.to_dict())
    at.selectbox(imports._INPUT).set_value(bulk.MIXED).run()
    assert button(at, "Import into practice session").disabled and not buttons(at)
    assert at.session_state[imports._LEDGER] == old
    at.selectbox(imports._INPUT).set_value(bulk.SECOND).run()
    button(at, "Import into practice session").click().run()
    at.toggle(imports._PREFIX + "inspect_labels").set_value(True).run()
    assert exports[-1] == labels.report() and "FV-12" in listing(at)
    button(at, "Reset import practice").click().run()
    assert not at.exception and not buttons(at) and imports._LEDGER not in at.session_state


def test_no_download_for_empty_filtered_selection(source_app):
    at, _ = source_app
    open_task(at, panel.BULK)
    at.selectbox(imports._INPUT).set_value(imports.MANUAL).run()
    at.number_input(imports._EXPECTED).set_value(1).run()
    at.file_uploader[0].set_value([("one.png", bulk.example(bulk.FIRST)[0], "image/png")]).run()
    button(at, "Import into practice session").click().run()
    at.toggle(imports._PREFIX + "inspect_labels").set_value(True).run()
    assert buttons(at) == [DOWNLOAD]
    at.toggle(imports._PREFIX + "labels_review").set_value(True).run()
    assert not at.exception and not buttons(at)
    assert any("No labels match" in item.value for item in at.info)
    assert not any('<ol class="fv-label-rows">' in item.proto.body for item in at.get("html"))


def test_mapping_permissions_and_logout(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.LABELS)
    at.toggle(ui.PREFIX + "review").set_value(True).run()
    assert buttons(at) == [DOWNLOAD]
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
    assert DOWNLOAD not in buttons(at)


def test_all_mapping_terms_are_localized():
    for value in (*ui.CATEGORIES.values(), *ui.GUIDANCE.values(), *ui.TERMS.values()):
        assert language.GREEK[value] != value
