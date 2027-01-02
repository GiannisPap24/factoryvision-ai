"""Only generated CPU inputs can run. Verify result invalidation and guarded exports."""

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
from factoryvision.app import training_ui as ui
from factoryvision.domain.training_sources import CR7, SYNTH

KEY = ui.PREFIX


def test_cpu_recipe_and_reports_are_scoped(source_app, monkeypatch):
    exports = []

    def capture(root, data):
        exports.append(json.loads(data))
        return lambda: data

    monkeypatch.setattr(panel, "evidence_download", capture)
    at, _ = source_app
    open_task(at, panel.TRAINING)
    at.radio(KEY + "view").set_value(ui.BENCH).run()
    assert not at.exception and not at.file_uploader and not at.camera_input
    assert exports[-1] == ui.training_benchmark.plan(CR7)
    assert buttons(at) == ["Download CPU recipe (JSON)"]
    at.button(key=KEY + "benchmark").click().run()
    assert not at.exception and exports[-1]["status"] == "MEASURED"
    assert buttons(at) == ["Download CPU report (JSON)"]
    anchor = exports[-1]["report_sha256"]
    switch(at, "el")
    assert exports[-1]["report_sha256"] == anchor
    assert any("1,5 MiB" in c.value for c in at.caption)
    assert buttons(at) == ["Λήψη αναφοράς CPU (JSON)"]
    at.selectbox(KEY + "bench_profile").set_value(SYNTH).run()
    assert exports[-1] == ui.training_benchmark.plan(SYNTH) and ui._RESULT not in at.session_state
    at.button(key=KEY + "benchmark").click().run()
    assert exports[-1]["recipe"]["source_profile"] == SYNTH and "summary" in exports[-1]
    monkeypatch.setattr(ui.training_cpu.metadata, "version", lambda _: "unapproved")
    at.button(key=KEY + "benchmark").click().run()
    assert exports[-1]["status"] == "STOPPED" and "summary" not in exports[-1]
    assert any("δεν είναι διαθέσιμος" in w.value for w in at.warning)
    at.radio(KEY + "view").set_value(ui.BUILD).run()
    assert ui._RESULT not in at.session_state and "cpu" not in exports[-1]
    at.radio(KEY + "view").set_value(ui.BENCH).run()
    assert "status" not in exports[-1] and not at.exception


def test_rebuild_failure_invalidates_prior_report(source_app, monkeypatch):
    at, _ = source_app
    open_task(at, panel.TRAINING)
    at.radio(KEY + "view").set_value(ui.BENCH).run()
    at.button(key=KEY + "benchmark").click().run()
    assert at.session_state[ui._RESULT]["status"] == "MEASURED"

    def held(*args):
        raise ValueError("private")

    with monkeypatch.context() as m:
        m.setattr(ui.training_dataset, "reproduce", held)
        at.run()
        assert not at.exception and ui._RESULT not in at.session_state
        assert not buttons(at) and any(
            "Preparation unavailable" in item.value for item in at.warning
        )
    at.run()
    assert buttons(at) == ["Download CPU recipe (JSON)"]


def test_benchmark_result_cleared_on_logout(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.TRAINING)
    at.radio(KEY + "view").set_value(ui.BENCH).run()
    at.button(key=KEY + "benchmark").click().run()
    assert at.session_state[ui._RESULT]["status"] == "MEASURED"
    button(at, "Sign out of station").click().run()
    assert not any(key.startswith(KEY) for key in at.session_state.to_dict())
    assert all(value in language.GREEK for value in ui.STOPS.values())
