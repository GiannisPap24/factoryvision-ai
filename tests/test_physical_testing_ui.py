"""Rehearse the physical testing worksheet with isolated, generated station data."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import labels, sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button

from factoryvision import physical_testing as pt
from factoryvision.app import physical_testing_ui as ui
from factoryvision.inference import metal_surface


def press(at, name):
    item = button(at, name)
    assert not item.disabled
    item.click().run()
    assert not at.exception


def key(at, suffix):
    if suffix.isdigit():
        suffix = at.session_state["fv_pt_values"][1] + "_" + suffix
    return "fv_pt_input_" + at.session_state[ui.REV] + "_" + suffix


def start(at):
    press(at.run(), "Physical Testing Wizard")
    assert at.title[0].value == "Physical Testing Wizard"
    assert "Start attended worksheet" not in labels(at)
    press(at, "Start rehearsal")
    assert at.get("download_button") and not at.camera_input
    assert not at.file_uploader and not at.get("text_input")


def fill(at, *, overrides=None):
    trial = at.session_state[ui.STATE]
    stage = pt.STAGES[trial.step]
    if stage.fields:
        if not trial.attended:
            press(at, "Fill example numbers")
        else:
            for field in stage.fields:
                at.number_input(key(at, field.name)).set_value(field.example)
            at.run()
        if overrides:
            for name, value in overrides.items():
                at.number_input(key(at, name)).set_value(value)
            at.run()
    for i in range(len(stage.checks)):
        at.checkbox(key(at, str(i))).check()
    press(at, "Record step")


def test_complete_rehearsal_and_no_station_records(source_app):
    at, engine = source_app
    start(at)
    press(at, "Record step")
    assert at.error and at.session_state[ui.STATE].step == 0
    for _ in range(3):
        fill(at)
    assert button(at, "Continue to first lot").disabled
    at.checkbox(key(at, "scale")).check().run()
    press(at, "Continue to first lot")
    fill(at)
    fill(at, overrides={"lot_code": 101})
    assert at.error and at.session_state[ui.STATE].step == 4
    at.number_input(key(at, "lot_code")).set_value(102).run()
    assert not at.checkbox(key(at, "0")).value
    for _ in range(3):
        fill(at)
    assert any(h.value == "Rehearsal complete" for h in at.subheader)
    assert at.session_state[ui.STATE].step == 7 and "Record step" not in labels(at)
    assert not list(engine.root.iterdir())
    assert button(at, "Discard and restart").disabled
    at.checkbox(key(at, "discard")).check().run()
    press(at, "Discard and restart")
    assert ui.STATE not in at.session_state and "Start rehearsal" in labels(at)


def test_submission_cannot_reuse_confirmations_on_edit_or_revert(source_app):
    at, _ = source_app
    start(at)
    press(at, "Fill example numbers")
    revisions = set()
    for changed in (49, 50):
        for i in range(3):
            at.checkbox(key(at, str(i))).check()
        at.run()
        old = button(at, "Record step").key
        revisions.add(old)
        at.number_input(key(at, "max_error_um")).set_value(changed)
        button(at, "Record step").click().run()
        assert not at.exception and at.session_state[ui.STATE].step == 0
        assert button(at, "Record step").key not in revisions
        assert not any(at.checkbox(key(at, str(i))).value for i in range(3))


def test_pause_navigation_language_and_abort(source_app):
    at, _ = source_app
    start(at)
    fill(at)
    switch(at, "el")
    assert at.title[0].value == "Οδηγός φυσικών δοκιμών"
    assert any("Μόνο ανθρώπινος έλεγχος" in item.value for item in at.caption)
    assert any(item.value == "Πάγκος και πρότυπο αναφοράς" for item in at.subheader)
    switch(at, "en")
    press(at, "Back to dashboard")
    press(at, "Physical Testing Wizard")
    press(at, "Reports")
    press(at, "Overview")
    assert at.session_state[ui.STATE].step == 1
    press(at, "Pause trial")
    assert "Record step" not in labels(at) and button(at, "Resume trial").disabled
    at.checkbox(key(at, "same")).check().run()
    press(at, "Resume trial")
    assert at.session_state[ui.STATE].pauses == (1,)
    assert button(at, "Stop and use manual procedure").disabled
    at.selectbox(key(at, "reason")).select(pt.REASONS[0]).run()
    press(at, "Stop and use manual procedure")
    assert at.error and "Record step" not in labels(at)
    press(at, "Confirm manual fallback in use")
    assert at.session_state[ui.STATE].fallback
    assert not at.session_state[ui.STATE].active


def test_over_limit_stops_before_lots(source_app):
    at, _ = source_app
    start(at)
    fill(at)
    fill(at)
    fill(at, overrides={"third_um": 10100})
    assert at.session_state[ui.STATE].stopped == pt.LIMIT
    assert not at.number_input and at.error
    assert "Record step" not in labels(at) and "Continue to first lot" not in labels(at)


@pytest.mark.parametrize("role", ["reader", "operator", "supervisor", "researcher", "admin"])
def test_protected_station_access_and_sign_out(source_app, station, role):
    at, _ = source_app
    sign_in(at.run(), role, station[1])
    if role not in pt.ATTENDED:
        assert "Physical Testing Wizard" not in labels(at)
        return
    press(at, "Physical Testing Wizard")
    assert button(at, "Start attended worksheet").disabled
    at.checkbox("fv_pt_permission").check().run()
    press(at, "Start attended worksheet")
    assert "Fill example numbers" not in labels(at)
    assert all(n.value is None for n in at.number_input)
    assert bool(at.get("download_button")) == (role == "supervisor")
    fill(at)
    assert at.session_state[ui.STATE].attended
    press(at, "Open manual MetalParts inspection")
    assert at.toggle("manual_mode").value
    assert at.selectbox("manual_group").value == "MetalParts"
    assert at.selectbox("fv_plate_mode").value == metal_surface.PROFILE
    assert not at.camera_input and at.radio("inspect_source").value == "Upload"
    press(at, "Overview")
    assert at.session_state[ui.STATE].step == 1
    press(at, "Sign out of station")
    assert ui.STATE not in at.session_state and not at.get("download_button")
