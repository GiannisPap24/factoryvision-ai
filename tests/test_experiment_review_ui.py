"""Exercise the existing session, export role and recovery form with generated reports."""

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

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import experiment_lab_ui as lab_ui
from factoryvision.app import experiment_review_ui as ui
from factoryvision.inference import experiment_review as review


def _open(at):
    open_task(at, panel.LAB)
    at.radio(lab_ui.MODE).set_value(ui.MODE).run()
    assert not at.exception and not buttons(at) and not at.table
    assert at.file_uploader and not at.camera_input


def _submit(at, report, expected):
    if report:
        at.file_uploader[0].upload("review.json", json.dumps(report).encode(), "application/json")
    at.text_input(key=ui.PREFIX + "expected").set_value(expected)
    button(at, "Verify and reopen").click().run()


def test_session_review_reproduces_and_exports_both_formats_in_two_languages(
    source_app, monkeypatch
):
    exports = []

    def export(root, body):
        exports.append(body)
        return lambda: body

    monkeypatch.setattr(panel, "evidence_download", export)
    at, _ = source_app
    _open(at)
    at.button(key=ui.PREFIX + "run").click().run()
    assert not at.exception and not at.file_uploader
    assert buttons(at) == ["Save review (JSON)", "Save summary (Markdown)"]
    assert len(at.table) == 2 and len(at.session_state[lab_ui.BOOK]) == 3
    report = review.build({}, complete=True)
    assert json.loads(exports[0]) == report and exports[1] == review.markdown(report)
    pair = ui.PREFIX + "pair_" + report["report_sha256"]
    assert len(at.selectbox(pair).options) == 18
    assert any("9 of 9" in s.value for s in at.success)
    assert any("10 / 24 → 16 / 24" in h.proto.body for h in at.get("html"))
    at.selectbox(pair).set_value(2).run()
    assert any("Only the shape limit" in c.value for c in at.caption)
    switch(at, "el")
    assert at.selectbox(pair).value == 2
    assert any("Αναπαράχθηκαν 9" in s.value for s in at.success)
    assert any("Χαμένες αντιστοιχίες" in h.proto.body for h in at.get("html"))
    assert buttons(at) == ["Αποθήκευση ανασκόπησης (JSON)", "Αποθήκευση σύνοψης (Markdown)"]
    assert exports[-2:] == exports[:2]
    switch(at, "en")
    at.radio(lab_ui.MODE).set_value("Shape search").run()
    assert buttons(at) == ["Download experiment (JSON)"]
    assert json.loads(exports[-1])["budget"] == 15
    at.radio(lab_ui.MODE).set_value(ui.MODE).run()
    at.button(key=ui.PREFIX + "clear").click().run()
    assert not buttons(at) and not at.session_state[lab_ui.BOOK] and at.file_uploader
    _submit(at, report, report["report_sha256"])
    assert not at.exception and not at.file_uploader and len(at.table) == 2
    assert exports[-2:] == exports[:2]
    at.selectbox(panel.TASK).set_value(panel.TRAINING).run()
    assert not any(key.startswith(lab_ui.PREFIX) for key in at.session_state.to_dict())


@pytest.mark.parametrize("problem", ["empty", "wrong", "overlong", "incomplete"])
def test_failed_restore_is_empty_and_never_uses_submitted_data(source_app, problem):
    at, _ = source_app
    _open(at)
    assert at.text_input(key=ui.PREFIX + "expected").proto.max_chars > 64
    report = review.build({}, complete=True)
    digest = report["report_sha256"]
    if problem == "empty":
        report = None
    if problem == "wrong":
        digest = "f" * 64
    if problem == "overlong":
        digest += "e"
    if problem == "incomplete":
        report["comparisons"].pop()
        report["comment"] = "private"
    _submit(at, report, digest)
    assert (
        not at.exception and not buttons(at) and not at.table and not at.session_state[lab_ui.BOOK]
    )
    assert any("did not reproduce" in w.value for w in at.warning)
    assert all("private" not in w.value for w in at.warning)


def test_partial_history_no_paused_rows_and_stale_review_withholds_all_files(source_app):
    at, _ = source_app
    open_task(at, panel.LAB)
    at.button(key=lab_ui.PREFIX + "step").click().run()
    at.radio(lab_ui.MODE).set_value(ui.MODE).run()
    assert lab_ui.PAUSE not in at.session_state and not buttons(at)
    at.radio(lab_ui.MODE).set_value("Shape search").run()
    at.selectbox(lab_ui.STRATEGY).set_value("slender").run()
    at.button(key=lab_ui.PREFIX + "run").click().run()
    at.radio(lab_ui.MODE).set_value(ui.MODE).run()
    assert not at.exception and len(buttons(at)) == 2 and len(at.table) == 1
    assert any("same strategy" in row.value for row in at.info)
    book = at.session_state[lab_ui.BOOK]
    assert len(book) == 1
    book[next(iter(book))] = "0" * 64
    at.button(key=ui.PREFIX + "run").click().run()
    assert not at.exception and not buttons(at) and not at.table and at.warning
    assert len(at.session_state[lab_ui.BOOK]) == 1
    at.button(key=ui.PREFIX + "clear").click().run()
    assert at.file_uploader and not at.session_state[lab_ui.BOOK]


def test_review_sign_out_and_operator_access(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    _open(at)
    at.button(key=ui.PREFIX + "run").click().run()
    assert len(buttons(at)) == 2
    button(at, "Sign out of station").click().run()
    assert not any(key.startswith(lab_ui.PREFIX) for key in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not buttons(at)
    assert not any(item.key == panel.TASK for item in at.selectbox)
