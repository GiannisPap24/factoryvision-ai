"""Exercise the actual workbench, scoped downloads and recipe history without a model."""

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
from test_study_controls import _report

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import experiment_lab_ui as ui
from factoryvision.app import language
from factoryvision.inference import experiment_lab as lab

KEY = ui.PREFIX


def test_rebuild_compare_restore_and_clear(source_app, monkeypatch):
    exports = []

    def capture(root, payload):
        exports.append(json.loads(payload))
        return lambda: payload

    monkeypatch.setattr(panel, "evidence_download", capture)
    at, _ = source_app
    open_task(at, panel.LAB)
    assert not at.file_uploader and not at.camera_input and not buttons(at)
    at.button(key=KEY + "run").click().run()
    assert not at.exception and exports[-1] == lab.run("all", 15)
    assert at.button(key=KEY + "run").label == "Run synthetic experiment"
    assert buttons(at) == ["Download experiment (JSON)"]
    digest = exports[-1]["report_sha256"]
    assert at.session_state[ui.BOOK] == {("all", 15): digest}
    assert any("24 / 24" in h.proto.body for h in at.get("html"))
    at.selectbox(KEY + digest + "run").set_value("expanded").run()
    at.selectbox(KEY + digest + "example").set_value(7).run()
    switch(at, "el")
    assert exports[-1]["report_sha256"] == digest
    assert at.selectbox(KEY + digest + "example").value == 7
    assert at.selectbox(KEY + digest + "run").value == "expanded"
    assert buttons(at) == ["Λήψη πειράματος (JSON)"]
    assert any("διακεκομμένο" in x.value.lower() for x in at.caption)
    assert all(value in language.GREEK for value in ui.NAMES.values())
    at.button(key=KEY + "run").click().run()
    assert at.success and len(at.session_state[ui.BOOK]) == 1
    at.selectbox(ui.STRATEGY).set_value("slender").run()
    at.selectbox(ui.CAP).set_value(5).run()
    assert not buttons(at) and not at.table
    at.button(key=KEY + "run").click().run()
    assert not at.exception and exports[-1] == lab.run("slender", 5)
    assert len(at.session_state[ui.BOOK]) == 2
    at.button(key=KEY + "open_" + digest).click().run()
    assert not at.exception and exports[-1]["report_sha256"] == digest
    assert at.selectbox(ui.CAP).value == 15 and at.selectbox(ui.STRATEGY).value == "all"
    assert at.button(key=KEY + "open_" + digest).disabled
    at.button(key=KEY + "clear").click().run()
    assert not at.exception and not at.session_state[ui.BOOK] and not buttons(at)
    at.button(key=KEY + "run").click().run()
    at.selectbox(panel.TASK).set_value(panel.TRAINING).run()
    assert not any(key.startswith(KEY) for key in at.session_state.to_dict())


@pytest.mark.parametrize("failure", ["error", "mismatch"])
def test_failed_rebuild_removes_download_and_entry(source_app, monkeypatch, failure):
    at, _ = source_app
    open_task(at, panel.LAB)
    at.button(key=KEY + "run").click().run()
    assert buttons(at)

    def fail(*args, **kwargs):
        if failure == "error":
            raise ValueError("private")
        return {"report_sha256": "a" * 64}

    monkeypatch.setattr(lab, "run", fail)
    at.run()
    assert not at.exception and not buttons(at) and not at.session_state[ui.BOOK]
    assert at.button(key=KEY + "run").label == "Run synthetic experiment"
    assert any("Experiment unavailable" in item.value for item in at.warning)
    assert all("private" not in item.value for item in at.warning)


def test_scoped_supervisor_only(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.LAB)
    at.button(key=KEY + "run").click().run()
    assert buttons(at) == ["Download experiment (JSON)"]
    button(at, "Sign out of station").click().run()
    assert not any(key.startswith(KEY) for key in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(item.key == panel.TASK for item in at.selectbox)
    assert not any(item.key == KEY + "run" for item in at.button)


def test_step_mode_is_separate_from_completed_versions(source_app, monkeypatch):
    at, _ = source_app
    open_task(at, panel.LAB)
    at.button(key=KEY + "step").click().run()
    assert not at.exception and not buttons(at) and not at.table
    assert at.session_state[ui.PAUSE]["round"] == 1
    assert any("shapes used 1" in text.value for text in at.caption)
    switch(at, "el")
    assert at.session_state[ui.PAUSE]["round"] == 1
    assert any("επιλεγμένα σχήματα 1" in text.value for text in at.caption)
    at.button(key=KEY + "step").click().run()
    assert at.session_state[ui.PAUSE]["round"] == 2
    at.selectbox(ui.CAP).set_value(5).run()
    assert ui.PAUSE not in at.session_state and not buttons(at)
    at.button(key=KEY + "step").click().run()
    at.button(key=KEY + "discard").click().run()
    assert ui.PAUSE not in at.session_state and not buttons(at)
    with monkeypatch.context() as m:

        def fail(*args):
            raise ValueError("private")

        m.setattr(lab, "advance", fail)
        at.button(key=KEY + "step").click().run()
        assert not at.exception and ui.PAUSE not in at.session_state
        assert any("δεν επαληθεύτηκε" in w.value for w in at.warning)
    for _ in range(5):
        at.button(key=KEY + "step").click().run()
    assert at.button(key=KEY + "step").disabled and not buttons(at)
    at.button(key=KEY + "run").click().run()
    assert ui.PAUSE not in at.session_state and not at.exception
    assert at.session_state[ui.BOOK][("all", 5)] == lab.run("all", 5)["report_sha256"]
    at.selectbox(ui.CAP).set_value(10).run()
    at.button(key=KEY + "step").click().run()
    at.button(key=KEY + "clear").click().run()
    assert not at.exception and ui.PAUSE not in at.session_state and not at.session_state[ui.BOOK]


def test_batch_rehearsal_is_explicit_scoped_and_invalidated(source_app, monkeypatch):
    at, _ = source_app
    open_task(at, panel.LAB)
    at.button(key=KEY + "step").click().run()
    at.radio(ui.MODE).set_value(ui.CPU).run()
    assert not at.exception and ui.PAUSE not in at.session_state and not buttons(at)
    at.button(key=KEY + "epochs").click().run()
    assert not at.exception and buttons(at) == ["Download experiment (JSON)"]
    first = at.session_state[ui.RECORD]
    assert first["source_profile"] == "cr7-det"
    at.radio(KEY + "size").set_value(4).run()
    switch(at, "el")
    assert at.session_state[ui.RECORD] == first
    assert at.radio(KEY + "size").value == 4 and len(at.table) == 1
    assert buttons(at) == ["Λήψη πειράματος (JSON)"]
    at.selectbox(KEY + "profile").set_value("synthetic-metal").run()
    assert not buttons(at) and ui.RECORD not in at.session_state
    at.button(key=KEY + "epochs").click().run()
    assert at.session_state[ui.RECORD]["source_profile"] == "synthetic-metal"
    at.session_state[ui.RECORD]["epochs"].clear()
    at.run()
    assert not at.exception and not buttons(at) and ui.RECORD not in at.session_state
    at.button(key=KEY + "epochs").click().run()
    with monkeypatch.context() as m:
        m.setattr(ui.benchmark.training_cpu.metadata, "version", lambda _: "invalid")
        at.button(key=KEY + "epochs").click().run()
        assert not buttons(at) and ui.RECORD not in at.session_state
    at.button(key=KEY + "epochs").click().run()
    at.radio(ui.MODE).set_value("Shape search").run()
    assert not at.exception and ui.RECORD not in at.session_state and not buttons(at)


def test_study_controls_are_explicit_and_never_serve_a_stale_download(source_app, monkeypatch):
    at, _ = source_app
    calls = []
    exports = []

    def run(digest):
        calls.append(digest)
        return _report()

    def export(root, body):
        exports.append(json.loads(body))
        return lambda: body

    monkeypatch.setattr(ui.study_controls, "run", run)
    monkeypatch.setattr(panel, "evidence_download", export)
    open_task(at, panel.LAB)
    at.button(key=KEY + "step").click().run()
    at.radio(ui.MODE).set_value(ui.GUARDS).run()
    assert not calls and not buttons(at) and ui.PAUSE not in at.session_state
    at.button(key=KEY + "guards").click().run()
    assert not at.exception and exports[-1] == _report() and len(at.table) == 1
    assert buttons(at) == ["Download experiment (JSON)"]
    switch(at, "el")
    assert at.button(key=KEY + "guards").label == "Εκτέλεση ελέγχου διακοπής στα Windows"
    assert any("5 έλεγχοι" in s.value for s in at.success)
    assert calls == [_report()["recipe_sha256"]] and buttons(at) == ["Λήψη πειράματος (JSON)"]
    assert all(k in language.GREEK for k in ui.STOPS.values())
    assert all(s in language.GREEK for pair in ui.CHECKS.values() for s in pair)
    at.session_state[ui.GUARD_RESULT][1]["observations"].pop()
    at.run()
    assert at.warning and not buttons(at) and ui.GUARD_RESULT not in at.session_state
    at.button(key=KEY + "guards").click().run()
    assert buttons(at)
    monkeypatch.setattr(
        ui.study_controls,
        "run",
        lambda _: dict(status="STOPPED", step="memory", reason="unexpected_result"),
    )
    at.button(key=KEY + "guards").click().run()
    assert at.warning and not buttons(at) and not at.table
    assert any("Όριο 64 MiB" in row.value for row in at.caption)
    at.radio(ui.MODE).set_value(ui.CPU).run()
    assert ui.GUARD_RESULT not in at.session_state and not at.exception


def test_busy_stop_check_replaces_previous_success_and_allows_explicit_retry(
    source_app, monkeypatch
):
    at, _ = source_app
    attempts = iter([_report(), dict(status="STOPPED", step=None, reason="busy"), _report()])
    monkeypatch.setattr(ui.study_controls, "run", lambda _: next(attempts))
    open_task(at, panel.LAB)
    at.radio(ui.MODE).set_value(ui.GUARDS).run()
    at.button(key=KEY + "guards").click().run()
    assert buttons(at)
    at.button(key=KEY + "guards").click().run()
    assert not at.exception and not buttons(at) and not at.table
    assert any(ui.STOPS["busy"] in w.value for w in at.warning)
    assert not any("Stopped at" in c.value for c in at.caption)
    at.run()
    assert not buttons(at) and not at.exception
    at.button(key=KEY + "guards").click().run()
    assert not at.exception and buttons(at) and len(at.table) == 1
    assert not any(ui.STOPS["busy"] in w.value for w in at.warning)


def test_later_cleanup_failure_withdraws_earlier_result(source_app, monkeypatch):
    at, _ = source_app
    monkeypatch.setattr(ui.study_controls, "run", lambda _: _report())
    open_task(at, panel.LAB)
    at.radio(ui.MODE).set_value(ui.GUARDS).run()
    at.button(key=KEY + "guards").click().run()
    assert buttons(at)
    monkeypatch.setattr(ui.study_controls, "cleanup_unconfirmed", lambda: True)
    at.run()
    assert not at.exception and not buttons(at) and ui.GUARD_RESULT not in at.session_state
    assert not any(b.key == KEY + "guards" for b in at.button)
    assert any("cleanup could not" in w.value for w in at.warning)


def test_deferred_control_record_after_cleanup_failure(monkeypatch):
    delivery = []
    monkeypatch.setattr(
        ui,
        "st",
        type(
            "Display",
            (),
            {
                "caption": lambda text: None,
                "text": lambda text: None,
                "download_button": lambda label, callback, **kwargs: delivery.append(callback),
            },
        ),
    )
    monkeypatch.setattr(panel, "evidence_download", lambda root, data: lambda: data)
    block = []
    ui._download(None, "test", "a" * 64, b"report", blocked=lambda: bool(block))
    assert delivery[0]() == b"report"
    block.append(True)
    assert delivery[0]() == b""


def test_stop_controls_clear_on_sign_out(source_app, station, monkeypatch):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    monkeypatch.setattr(ui.study_controls, "run", lambda _: _report())
    open_task(at, panel.LAB)
    at.radio(ui.MODE).set_value(ui.GUARDS).run()
    at.button(key=KEY + "guards").click().run()
    assert buttons(at)
    button(at, "Sign out of station").click().run()
    assert ui.GUARD_RESULT not in at.session_state and not buttons(at)
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not any(item.key == KEY + "guards" for item in at.button)
