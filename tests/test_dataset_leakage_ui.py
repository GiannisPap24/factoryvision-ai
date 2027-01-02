"""Audit simulation, comparison and import boundaries in the real Streamlit session."""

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
from factoryvision.app import dataset_leakage_ui as ui
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_import as bulk
from factoryvision.inference import dataset_leakage as service
from factoryvision.inference.dataset_examples import SAMPLES

DOWNLOAD = "Download leakage report (JSON)"


def reports(monkeypatch):
    exports = []

    def capture(root, payload):
        if not payload.startswith(b"PK"):
            exports.append(json.loads(payload))
        return lambda: payload

    monkeypatch.setattr(panel, "evidence_download", capture)
    return exports


def pair(at):
    return next(s for s in at.selectbox if s.key and "_pair_FV-" in s.key)


def groups(at):
    assert not at.exception
    return next(x.proto.body for x in at.get("html") if "fv-link-groups" in x.proto.body)


def test_select_pair_compare_layout_and_language(source_app, monkeypatch):
    exports = reports(monkeypatch)

    def forbidden(*args, **kwargs):
        pytest.fail("Leakage practice must not touch the proposal builder")

    monkeypatch.setattr(ds, "build", forbidden)
    monkeypatch.setattr(ds, "candidate", forbidden)
    at, _ = source_app
    open_task(at, panel.LEAKAGE)
    assert buttons(at) == [DOWNLOAD] and not at.file_uploader and not at.camera_input
    assert exports[-1] == service.inspect()[0]
    assert "FV-04 + FV-05 + CR-05" in groups(at) and groups(at).count("Split conflict") == 5
    assert any("Opposite faces" in info.value for info in at.info)
    for code, detail in [
        ("FV-03 ↔ CP-03", "decoded RGB"),
        ("FV-07 ↔ LT-07", "7 of 255"),
        ("FV-05 ↔ CR-05", "x = 51, y = 40"),
    ]:
        pair(at).set_value(code).run()
        assert not at.exception and any(detail in info.value for info in at.info)
        assert exports[-1] == exports[0]
    at.toggle(ui.PREFIX + "grouped").set_value(True).run()
    assert "Split conflict" not in groups(at)
    assert exports[-1] == service.inspect(grouped=True)[0]
    switch(at, "el")
    assert pair(at).value == "FV-05 ↔ CR-05"
    assert any("αντιστοιχεί σε περιοχή" in info.value for info in at.info)
    assert buttons(at) == [language.GREEK[DOWNLOAD]]
    assert "Ένα υποσύνολο" in groups(at)
    assert exports[-1] == service.inspect(grouped=True)[0]
    at.selectbox(panel.TASK).set_value(panel.LABELS).run()
    assert not any(key.startswith(ui.PREFIX) for key in at.session_state.to_dict())


def test_bulk_refresh_reset_and_one_view(source_app, monkeypatch):
    exports = reports(monkeypatch)
    at, _ = source_app
    open_task(at, panel.BULK)
    at.selectbox(imports._INPUT).set_value(imports.MANUAL).run()
    at.number_input(imports._EXPECTED).set_value(1).run()
    at.file_uploader[0].set_value([("one.png", bulk.example(bulk.FIRST)[0], "image/png")]).run()
    button(at, "Import into practice session").click().run()
    key = imports._PREFIX + "inspect_links"
    at.toggle(key).set_value(True).run()
    assert exports[-1] == service.inspect(SAMPLES[:1])[0]
    assert any("No linked pairs" in info.value for info in at.info)
    assert not any(s.key and "_pair_FV-" in s.key for s in at.selectbox)
    button(at, "Reset import practice").click().run()
    assert not buttons(at)
    button(at, "Import into practice session").click().run()
    previous = at.session_state[imports._LEDGER]
    at.toggle(key).set_value(True).run()
    assert exports[-1] == service.inspect(SAMPLES[:6])[0]
    assert "FV-07" not in groups(at) and "CP-03" not in groups(at)
    at.toggle(imports._PREFIX + "links_grouped").set_value(True).run()
    assert at.session_state[imports._LEDGER] == previous
    button(at, "Check another batch").click().run()
    assert not at.exception and not buttons(at)
    button(at, "Import into practice session").click().run()
    at.toggle(key).set_value(True).run()
    assert exports[-1] == service.inspect(SAMPLES)[0]
    button(at, "Reset import practice").click().run()
    assert not at.exception and not buttons(at) and imports._LEDGER not in at.session_state


def test_leakage_restricted_and_cleared_on_logout(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.LEAKAGE)
    at.toggle(ui.PREFIX + "grouped").set_value(True).run()
    assert buttons(at) == [DOWNLOAD]
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
    assert DOWNLOAD not in buttons(at)


def test_translation_of_visible_reasons():
    for text in (*ui.REASONS.values(), panel.LEAKAGE, DOWNLOAD):
        assert language.GREEK[text] != text
