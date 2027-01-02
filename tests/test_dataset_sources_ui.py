"""5K.1.1 uses only built-in metadata in the real Research workspace."""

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
from factoryvision.app import language
from factoryvision.domain import dataset_sources

PREFIX = "fv_dataset_sources_"
PRIMARY = PREFIX + "first"
SECOND = PREFIX + "second"
CHECK = PREFIX + "check"
DOWNLOAD = "Download source review (JSON)"


def test_comparison_preserves_locale_but_never_carries_over_a_source(source_app, monkeypatch):
    exports = []

    def capture(root, payload):
        exports.append(json.loads(payload))
        return lambda: payload

    monkeypatch.setattr(panel, "evidence_download", capture)
    at, _ = source_app
    open_task(at, panel.SOURCES)
    assert buttons(at) == [DOWNLOAD] and not at.file_uploader and not at.camera_input
    assert at.selectbox(PRIMARY).value == "fraunhofer"
    assert len(at.selectbox(PRIMARY).options) == 5
    assert len(at.selectbox(CHECK).options) == 13
    assert "Fraunhofer ITWM" not in at.selectbox(SECOND).options
    assert exports[-1] == dataset_sources.report(["fraunhofer"])
    assert any("2.5 MP" in note.value for note in at.caption)
    assert any("aluminium versus steel" in m.value for m in at.markdown)
    assert any("README describes steel" in m.value for m in at.markdown)
    at.selectbox(SECOND).set_value("chukyo").run()
    at.selectbox(CHECK).set_value("label_protocol").run()
    assert not at.exception
    assert exports[-1] == dataset_sources.report(["fraunhofer", "chukyo"])
    switch(at, "el")
    assert buttons(at) == [language.GREEK[DOWNLOAD]]
    assert at.selectbox(SECOND).value == "chukyo" and at.selectbox(CHECK).value == "label_protocol"
    assert any("μασκών κατηγορίας 4" in m.value for m in at.markdown)
    assert any("γρατζουνιά είναι η κατηγορία 4" in m.value for m in at.markdown)
    assert any("1.296" in item.proto.body for item in at.get("html"))
    switch(at, "en")
    at.selectbox(PRIMARY).set_value("chukyo").run()
    assert not at.exception and at.selectbox(SECOND).value == "No comparison"
    assert exports[-1] == dataset_sources.report(["chukyo"])
    assert CHECK not in at.session_state and not any("2.5 MP" in c.value for c in at.caption)
    at.selectbox(SECOND).set_value("fraunhofer").run()
    assert at.selectbox(CHECK).value == "release_inventory"
    at.selectbox(PRIMARY).set_value("nattee").run()
    assert not at.exception and exports[-1] == dataset_sources.report(["nattee", "fraunhofer"])
    at.selectbox(panel.TASK).set_value(panel.ALUMINIUM).run()
    assert not any(key.startswith(PREFIX) for key in at.session_state.to_dict())
    assert buttons(at) == ["Download report (PDF)"]


def test_sources_require_export_access_and_clear_on_sign_out(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.SOURCES)
    at.selectbox(SECOND).set_value("kolektor").run()
    assert buttons(at) == [DOWNLOAD]
    button(at, "Sign out of station").click().run()
    assert not any(key.startswith(PREFIX) for key in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
    assert DOWNLOAD not in buttons(at)


def test_all_source_text_and_checks_have_greek_labels():
    for row in dataset_sources.report()["sources"].values():
        for key in ("access", "issue", "acquisition", "labels", "next_step"):
            assert row[key] in language.GREEK
        for check in row.get("checks", {}).values():
            assert check["known"] in language.GREEK
            assert check["needed"] in language.GREEK
