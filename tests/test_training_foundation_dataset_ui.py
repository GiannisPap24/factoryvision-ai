"""Generated Dataset V1 review, evidence boundaries and English/Greek switches."""

import json

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_manager_ui import open_task
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_shift_ui import buttons

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.app import training_ui as ui
from factoryvision.domain.training_sources import CR7, SYNTH

KEY = ui.PREFIX


def _build(at, monkeypatch):
    exports = []

    def capture(root, data):
        exports.append(json.loads(data))
        return lambda: data

    monkeypatch.setattr(panel, "evidence_download", capture)
    open_task(at, panel.TRAINING)
    at.radio(KEY + "view").set_value(ui.BUILD).run()
    assert not at.exception and not at.file_uploader and not at.camera_input
    return exports


def test_generated_dataset_review_bound_to_selection(source_app, monkeypatch):
    at, _ = source_app
    exports = _build(at, monkeypatch)
    assert exports[-1] == ui.training_dataset.reproduce(CR7, "baseline")
    assert any("Pixel edges" in c.value for c in at.caption)
    assert "cpu" not in exports[-1]
    at.button(key=KEY + "run_cpu").click().run()
    assert not at.exception
    cpu = exports[-1]["cpu"]
    assert cpu["status"] == "REPRODUCED"
    assert cpu["manifest_sha256"] == exports[-1]["manifest_sha256"]
    initial = KEY + f"row_{CR7}_baseline"
    at.selectbox(initial).set_value(4).run()
    assert exports[-1]["cpu"] == cpu
    switch(at, "el")
    assert at.selectbox(initial).value == 4
    assert "Λήψη συνθετικού καταλόγου (JSON)" in buttons(at)
    at.selectbox(KEY + "profile").set_value(SYNTH).run()
    assert initial not in at.session_state
    assert at.selectbox(KEY + f"row_{SYNTH}_baseline").value == 1
    assert exports[-1] == ui.training_dataset.reproduce(SYNTH, "baseline")
    assert ui._CPU not in at.session_state
    assert any("ολόκληρη την εικόνα" in c.value for c in at.caption)
    at.button(key=KEY + "run_cpu").click().run()
    assert exports[-1]["cpu"]["status"] == "REPRODUCED"
    assert exports[-1]["cpu"]["batch_sha256"] != cpu["batch_sha256"]
    at.selectbox(KEY + "scenario").set_value("annotations").run()
    assert "cpu" not in exports[-1] and ui._CPU not in at.session_state
    assert exports[-1]["manifest"]["counts"]["excluded"] == 5
    held = KEY + f"row_{SYNTH}_annotations"
    assert at.selectbox(held).value == 1
    assert at.selectbox(held).options[0] == "01 · Εκτός κατανομής"
    assert any("Κατηγορία ελέγχου · Πολλαπλά ευρήματα" in c.value for c in at.caption)
    at.selectbox(held).set_value(2).run()
    assert any("Κατηγορία ελέγχου · Άγνωστο" in c.value for c in at.caption)
    assert not at.exception and len(at.warning) >= 2
    assert not any(b.key == KEY + "run_cpu" for b in at.button)
    switch(at, "en")
    at.selectbox(KEY + "scenario").set_value("leakage").run()
    assert held not in at.session_state
    leakage = KEY + f"row_{SYNTH}_leakage"
    assert at.selectbox(leakage).options[0] == "01 · Excluded"
    assert any("Review category · Scratch" in c.value for c in at.caption)
    at.selectbox(leakage).set_value(9).run()
    assert any("Both views" in c.value for c in at.warning)
    assert exports[-1] == ui.training_dataset.reproduce(SYNTH, "leakage")
    assert buttons(at) == ["Download generated manifest (JSON)"]
    assert not at.exception


def test_no_stale_result_after_failed_check_or_view_change(source_app, monkeypatch):
    at, _ = source_app
    exports = _build(at, monkeypatch)
    monkeypatch.setattr(ui.training_cpu.metadata, "version", lambda _: "missing")
    at.button(key=KEY + "run_cpu").click().run()
    assert not at.exception and exports[-1]["cpu"]["status"] == "UNAVAILABLE"
    assert any("CPU check unavailable" in c.value for c in at.warning)
    at.radio(KEY + "view").set_value(ui.PLAN).run()
    assert ui._CPU not in at.session_state
    at.radio(KEY + "view").set_value(ui.BUILD).run()
    assert "cpu" not in exports[-1]
    at.button(key=KEY + "run_cpu").click().run()
    at.selectbox(panel.TASK).set_value(panel.SOURCES).run()
    assert not at.exception and not any(k.startswith(KEY) for k in at.session_state.to_dict())


def test_dataset_messages_in_both_languages():
    for catalog in (ui.PROFILES, ui.SCENARIOS, ui.ROLES, ui.REASONS):
        assert all(value in language.GREEK for value in catalog.values())
