"""Guided setup comparisons inside Inspect without camera or inference."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_launch_readiness import source_app as source_app
from test_reinspection import picture
from test_reinspection_ui import find
from test_review_app import button

from factoryvision.inference import shift_check as shift


def start(at, manual=False):
    at.selectbox("workspace_page").set_value("Image inspection").run()
    if manual:
        at.toggle("manual_mode").set_value(True).run()
    at.file_uploader[0].set_value(("input.png", picture(), "image/png")).run()
    assert not at.exception
    at.toggle("fv_shift_open").set_value(True).run()
    assert not at.exception


def reference():
    reading = shift.Reading(5, (20, 20, 80, 80), "Manual", "Manual", 156.0, 10.0, 112.0, 5.0)
    return shift.Card(
        7,
        "cashew",
        "Upload",
        640,
        480,
        reading,
        shift.Reading(6, (19, 20, 79, 80), "Manual", "Manual", 164.0, 8.0, 115.0, 6.0),
    )


def set_numbers(at, number):
    at.number_input("fv_shift_setup").set_value(7)
    at.number_input("fv_shift_number").set_value(number).run()
    assert not at.exception


def buttons(at):
    return [b.proto.label for b in at.get("download_button")]


@pytest.mark.parametrize("manual,metal", [(False, False), (False, True), (True, False)])
def test_reference_needs_consent_bound_to_capture_and_modes(source_app, manual, metal):
    at, _ = source_app
    at.run()
    if metal:
        at.selectbox[0].set_value("MetalParts (experimental)").run()
    start(at, manual)
    at.radio("fv_shift_action").set_value("Start a reference").run()
    set_numbers(at, 1)
    assert any("Unknown camera" in w.value for w in at.warning)
    assert "Download shift card" not in buttons(at)
    find(at.checkbox, "I approve this reference").check().run()
    assert "Download shift card" in buttons(at)
    find(at.selectbox, "Exposure mode").set_value("Manual").run()
    assert "Download shift card" not in buttons(at)
    find(at.slider, "Horizontal extent").set_value((42, 43)).run()
    assert not at.exception and any("at least 5%" in w.value for w in at.info)
    find(at.slider, "Horizontal extent").set_value((22, 83)).run()
    find(at.checkbox, "I approve this reference").check().run()
    at.file_uploader[0].set_value(("replacement.png", picture(False), "image/png")).run()
    assert not at.exception and "Download shift card" not in buttons(at)
    at.selectbox("workspace_page").set_value("Reports").run()
    assert not any(k.startswith("fv_shift_") for k in at.session_state.to_dict())


def test_prior_shift_and_reference_check_current_image(source_app):
    at, _ = source_app
    start(at.run())
    upload = at.file_uploader("fv_shift_in")
    upload.set_value(("card.json", b"{}", "application/json")).run()
    assert not at.exception and any("Invalid shift card" in e.value for e in at.error)
    payload = shift.issue(reference(), approved=True)
    at.file_uploader("fv_shift_in").set_value(("card.json", payload, "application/json")).run()
    find(at.checkbox, "I checked the card").check().run()
    set_numbers(at, 8)
    assert any("consecutive" in e.value for e in at.warning)
    set_numbers(at, 7)
    assert any("Reported modes differ" in e.value for e in at.warning)
    assert any("Δ Previous" in t.value.columns for t in at.table)
    find(at.checkbox, "I reviewed the comparison").check().run()
    assert "Download shift card" in buttons(at)
    assert button(at, "Run inspection").disabled
    button(at, "Clear image and results").click().run()
    assert not at.exception and "Download shift card" not in buttons(at)
    assert "fv_shift_in" not in at.session_state


def test_operator_can_compare_but_cannot_issue(source_app, station):
    at, _ = source_app
    users, password = station
    payload = shift.issue(reference(), approved=True)
    sign_in(at.run(), "operator", password)
    start(at)
    assert not any(w.key == "fv_shift_action" for w in at.radio)
    at.file_uploader("fv_shift_in").set_value(("card.json", payload, "application/json")).run()
    find(at.checkbox, "I checked the card").check().run()
    set_numbers(at, 7)
    assert any("supervisor can issue" in c.value for c in at.caption)
    assert "Download shift card" not in buttons(at)
    button(at, "Sign out of station").click().run()
    assert not at.exception and "fv_shift_in" not in at.session_state
