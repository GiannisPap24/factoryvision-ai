"""Supervised training preparation in the offline Reports workspace."""

import json

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_manager_ui import open_task
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language, training_ui
from factoryvision.domain import training_sources as sources

KEY = training_ui.PREFIX


def test_training_plans_and_generated_checks_do_not_cross(source_app, monkeypatch):
    exports = []

    def capture(root, data):
        exports.append(json.loads(data))
        return lambda: data

    monkeypatch.setattr(panel, "evidence_download", capture)
    at, _ = source_app
    open_task(at, panel.TRAINING)
    assert len(at.selectbox(KEY + "source").options) == 8
    for key in sources.SOURCE_IDS:
        at.selectbox(KEY + "source").set_value(key).run()
        assert not at.exception and not at.file_uploader and not at.camera_input
        assert exports[-1] == sources.plan(key)
        assert any(sources.record(key).title in m.value for m in at.markdown)
        assert buttons(at) == ["Download source plan (JSON)"]
    at.selectbox(KEY + "source").set_value(sources.SYNTH).run()
    switch(at, "el")
    assert at.selectbox(KEY + "source").value == sources.SYNTH
    assert any("Synthetic Industrial Metal Surface Defects" in m.value for m in at.markdown)
    assert any("15.000" in c.value for c in at.caption)
    assert any("συνθετικές κατηγορίες" in c.value for c in at.markdown)
    assert buttons(at) == ["Λήψη σχεδίου παραλαβής (JSON)"]
    at.radio(KEY + "view").set_value(training_ui.CHECK).run()
    for case in training_ui.CASES:
        at.selectbox(KEY + "case").set_value(case).run()
        assert not at.exception and KEY + "source" not in at.session_state
        assert buttons(at) == ["Λήψη δοκιμαστικού ελέγχου (JSON)"]
        report = exports[-1]
        assert report["source"] is None and report["case"] == case
        assert report["scope"] == "generated_only"
        assert not report["training_allowed"]
    switch(at, "en")
    assert at.selectbox(KEY + "case").value == "quality"
    assert any("too small" in c.value for c in at.warning)
    at.selectbox(panel.TASK).set_value(panel.SOURCES).run()
    assert not any(key.startswith(KEY) for key in at.session_state.to_dict())
    assert len(at.selectbox("fv_dataset_sources_first").options) == 5


def test_training_requires_export_and_clears_on_logout(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.TRAINING)
    at.radio(KEY + "view").set_value(training_ui.CHECK).run()
    assert buttons(at) == ["Download practice check (JSON)"]
    button(at, "Sign out of station").click().run()
    assert not any(key.startswith(KEY) for key in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(item.key == panel.TASK for item in at.selectbox)


def test_roles_and_cases_are_translated():
    for source in sources.SOURCE_IDS:
        item = sources.record(source)
        assert item.scope in language.GREEK and item.limitation in language.GREEK
        assert training_ui.ROUTES[item.route] in language.GREEK
    assert all(value in language.GREEK for value in training_ui.CASES.values())
