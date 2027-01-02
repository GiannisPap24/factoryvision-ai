"""Exercise the actual controls, protected delivery and task lifecycle."""

import json
from dataclasses import replace

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_manager_ui import open_task
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import dataset_allocation_ui as ui
from factoryvision.app import dataset_import_ui as imports
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.inference import dataset_allocation as service
from factoryvision.inference import dataset_builder as ds

DOWNLOAD = "Download locked practice plan (JSON)"
LOAD = "Load a valid example"
LOCK = "Lock practice plan"
RESET = "Start a new allocation exercise"


def test_repair_lock_language_and_restart(source_app, monkeypatch):
    exports = []

    def capture(root, payload):
        exports.append(json.loads(payload))
        return lambda: payload

    monkeypatch.setattr(panel, "evidence_download", capture)
    at, _ = source_app
    open_task(at, panel.ALLOCATION)
    assert not at.file_uploader and not at.camera_input
    assert button(at, LOCK).disabled and not buttons(at) and not exports
    assert any("V01, V09" in w.value for w in at.warning)
    assert {s.key for s in at.selectbox if s.key.startswith(ui.PREFIX)} == {
        ui.PREFIX + k for k in service.example()
    }
    at.selectbox(ui.PREFIX + "V01").set_value(ds.DEV).run()
    assert button(at, LOCK).disabled
    at.selectbox(ui.PREFIX + "V09").set_value(ds.CAL).run()
    assert not button(at, LOCK).disabled
    at.selectbox(ui.PREFIX + "V07").set_value(ds.DEV).run()
    at.selectbox(ui.PREFIX + "V11").set_value(ds.CAL).run()
    assert button(at, LOCK).disabled and not buttons(at)
    assert any("Assign at least one group" in w.value for w in at.warning)
    at.selectbox(ui.PREFIX + "V11").set_value(ds.EVAL).run()
    switch(at, "el")
    assert at.selectbox(ui.PREFIX + "V07").value == ds.DEV
    button(at, language.GREEK[LOCK]).click().run()
    assert not at.exception and buttons(at) == [language.GREEK[DOWNLOAD]]
    assert not any(s.key.startswith(ui.PREFIX) for s in at.selectbox)
    expected = service.locked(service.lock({**service.example(), "V07": ds.DEV}))
    assert exports[-1] == expected
    switch(at, "en")
    assert exports[-1] == expected and buttons(at) == [DOWNLOAD]
    button(at, RESET).click().run()
    assert button(at, LOCK).disabled and not buttons(at)
    assert ui._LOCK not in at.session_state
    assert at.selectbox(ui.PREFIX + "V01").value == ds.CAL


def test_preset_rechecks_and_drops_invalid_lock(source_app):
    at, _ = source_app
    open_task(at, panel.ALLOCATION)
    button(at, LOAD).click().run()
    assert not button(at, LOCK).disabled and not buttons(at)
    at.selectbox(ui.PREFIX + "V10").set_value(ds.EVAL).run()
    assert button(at, LOCK).disabled and not buttons(at)
    button(at, LOAD).click().run()
    button(at, LOCK).click().run()
    assert buttons(at) == [DOWNLOAD]
    at.session_state[ui._LOCK] = replace(at.session_state[ui._LOCK], digest="stale")
    at.run()
    assert not at.exception and not buttons(at)
    assert any("no longer matches" in e.value for e in at.error)
    at.selectbox(panel.TASK).set_value(panel.BALANCE).run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())


def test_unassigned_import_has_no_lock_or_export(source_app):
    at, _ = source_app
    open_task(at, panel.BULK)
    button(at, "Import into practice session").click().run()
    previous = at.session_state[imports._LEDGER]
    at.toggle(imports._PREFIX + "inspect_roles").set_value(True).run()
    assert not at.exception and not buttons(at)
    assert not any(b.label == LOCK for b in at.button)
    assert any("Views 6 · Unassigned groups 4" in i.value for i in at.info)
    switch(at, "el")
    assert any("Ομάδες χωρίς ανάθεση 4" in i.value for i in at.info)
    assert at.session_state[imports._LEDGER] == previous
    button(at, language.GREEK["Reset import practice"]).click().run()
    assert not at.exception and imports._LEDGER not in at.session_state


def test_access_and_sign_out(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.ALLOCATION)
    button(at, LOAD).click().run()
    button(at, LOCK).click().run()
    assert buttons(at) == [DOWNLOAD]
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
    assert DOWNLOAD not in buttons(at)


def test_localized_controls_and_explanations():
    for text in (
        *ui.LINKS.values(),
        *ui.REASONS.values(),
        *service.ROLES,
        panel.ALLOCATION,
        "Check split eligibility",
        DOWNLOAD,
        LOAD,
        LOCK,
        RESET,
    ):
        assert language.GREEK[text] != text
