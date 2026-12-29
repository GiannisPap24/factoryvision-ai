"""Manual workflows with generated images and strict no-model fixtures."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import labels, sign_in
from test_launch_readiness import source_app as source_app
from test_manual_inspection import add, frame
from test_review_app import button, review_widget

from factoryvision.demo import build_demo
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history, visual_store
from factoryvision.inference import manual_store as manual


def manual_mode(at):
    button(at, "Inspect").click().run()
    at.toggle("manual_mode").set_value(True).run()
    assert "Run inspection" not in labels(at) and not at.multiselect
    assert at.selectbox("manual_group").value == "General"


def upload(at):
    at.file_uploader[0].set_value(("anonymous-input.png", frame(), "image/png")).run()
    assert not at.exception and at.image
    at.checkbox("manual_ack").check().run()
    at.selectbox("manual_entry_defect").set_value("Dent").run()
    at.selectbox("manual_entry_severity").set_value("Major").run()


def consent(at):
    return next(c for c in at.checkbox if "may retain" in c.label)


def test_separate_user_flow_drafts_consent_and_no_model(source_app, monkeypatch):
    at, engine = source_app
    root = engine.root
    at.run()
    manual_mode(at)

    def forbidden(*args):
        pytest.fail("No model availability check in manual inspection")

    monkeypatch.setattr(engine, "statuses", forbidden)
    at.session_state["fv_history_mode"] = "save"
    upload(at)
    assert not any(b.label.startswith("Run ") for b in at.button)
    assert not any("Map" in img.caption for item in at.image for img in item.proto.imgs)
    assert not (root / manual.FILE).exists()
    assert button(at, "Save manual case").disabled
    consent(at).check().run()
    assert not button(at, "Save manual case").disabled
    at.slider[0].set_range(15, 55).run()
    assert not consent(at).value
    consent(at).check().run()
    at.selectbox("manual_entry_severity").set_value("Minor").run()
    assert not consent(at).value
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    assert not at.exception and at.success and not at.image and not at.file_uploader
    assert "input_digest" not in at.session_state
    assert "manual_entry_id" not in at.session_state
    at.run()
    (case,) = manual.cases(root)
    assert case.box == (15, 25, 55, 75) and case.first == manual.Observation("Dent", "Minor")
    assert b"anonymous-input" not in (root / manual.FILE).read_bytes()
    assert not (root / inspection_history.FILE).exists() and not (root / visual_store.FILE).exists()
    button(at, "Open case in Reports").click().run()
    assert not at.exception and at.selectbox("manual_selection").value == case.key
    assert not any(t.label == "Review this region" for t in at.toggle)
    assert button(at, "Delete manual case").disabled
    next(c for c in at.checkbox if c.label.startswith("Delete manual case")).check().run()
    button(at, "Delete manual case").click().run()
    assert not at.exception and manual.cases(root) == ()


def test_image_replacement_category_and_mode_resets(source_app):
    at, engine = source_app
    manual_mode(at.run())
    upload(at)
    consent(at).check().run()
    old = at.session_state["manual_entry_id"]
    at.file_uploader[0].set_value(("frame.png", build_demo().images[0], "image/png")).run()
    assert not at.checkbox("manual_ack").value and at.selectbox("manual_entry_defect").value is None
    assert at.session_state["manual_entry_id"] != old and "Save manual case" not in labels(at)
    at.selectbox("manual_group").set_value("MetalParts").run()
    assert not at.file_uploader[0].value and not at.image
    assert "manual_entry_id" not in at.session_state
    at.file_uploader[0].set_value(("bad.png", b"bad", "image/png")).run()
    assert at.error and not at.image and not at.exception
    upload(at)
    at.slider[1].set_range(0, 100).run()
    assert "Save manual case" not in labels(at) and at.warning
    assert at.selectbox("manual_entry_defect").value == "Dent"
    at.slider[1].set_range(15, 60).run()
    assert at.selectbox("manual_entry_severity").value == "Major"
    assert not consent(at).value and button(at, "Save manual case").disabled
    at.toggle("manual_mode").set_value(False).run()
    assert button(at, "Run inspection").disabled and not at.image
    assert not at.checkbox("cashew_ack").value and "manual_entry_id" not in at.session_state
    assert not manual.cases(engine.root)


def test_fake_camera_frame_and_clear(source_app):
    from test_inference import encoded

    at, engine = source_app
    manual_mode(at.run())
    at.radio("inspect_source").set_value("Camera").run()
    assert at.camera_input and not at.file_uploader
    at.camera_input[0].set_value(
        ("still.jpg", encoded(size=(640, 480), fmt="JPEG"), "image/jpeg")
    ).run()
    at.checkbox("manual_ack").check().run()
    at.selectbox("manual_entry_defect").set_value(manual.CLEAR).run()
    assert not any(s.label == "Severity" for s in at.selectbox)
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    assert not at.camera_input and not at.exception
    (case,) = manual.cases(engine.root)
    assert case.source == "Camera" and case.first == manual.Observation(manual.CLEAR, "None")
    button(at, "Next manual inspection").click().run()
    assert not at.camera_input and at.file_uploader and not at.image
    button(at, "Clear manual inspection").click().run()
    assert not at.exception and manual.cases(engine.root) == (case,)


def test_protected_operator_to_supervisor_then_reader(source_app, station):
    at, engine = source_app
    users, password = station
    sign_in(at.run(), "operator", password)
    manual_mode(at)
    upload(at)
    consent(at).check().run()
    at.checkbox("manual_entry_request").check().run()
    assert not consent(at).value
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    button(at, "Open case in Reports").click().run()
    assert "Delete manual case" not in labels(at)
    assert not any(t.label == "Review this region" for t in at.toggle)
    button(at, "Sign out of station").click().run()
    sign_in(at, "supervisor", password)
    button(at, "Reports").click().run()
    at.toggle("manual_open").set_value(True).run()
    at.checkbox("manual_pending").check().run()
    review_widget(at, "toggle", "Review this region").set_value(True).run()
    review_widget(at, "selectbox", "Defect type").set_value("Scratch").run()
    review_widget(at, "selectbox", "Severity").set_value("Minor").run()
    assert button(at, "Save second review").disabled
    review_widget(at, "checkbox", "I reviewed this crop and confirm my observation.").check().run()
    button(at, "Save second review").click().run()
    assert not at.exception and at.success and not at.checkbox("manual_pending").value
    assert "Save second review" not in labels(at)
    button(at, "Sign out of station").click().run()
    sign_in(at, "reader", password)
    at.toggle("manual_open").set_value(True).run()
    assert "Inspect" not in labels(at) and "Delete manual case" not in labels(at)
    assert any("Observations differ" in m.value for m in at.markdown)
    with access.bind(engine.root, users["reader"]):
        (case,) = manual.cases(engine.root)
        assert case.first.defect == "Dent" and case.second.defect == "Scratch"
        assert case.author != case.reviewer


def test_supervisor_self_review_and_stale_selection(source_app, station):
    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["supervisor"]):
        key = add(engine.root, request_review=True)
        (case,) = manual.cases(engine.root)
    sign_in(at.run(), "supervisor", password)
    button(at, "Reports").click().run()
    at.toggle("manual_open").set_value(True).run()
    assert not any(t.label == "Review this region" for t in at.toggle)
    with access.bind(engine.root, users["supervisor"]):
        manual.remove(engine.root, key, case.version, confirmed=True)
    button(at, "Refresh manual cases").click().run()
    assert not at.exception and "Delete manual case" not in labels(at)


@pytest.mark.parametrize("target", ["Inspect", "Compare"])
def test_mode_switch_preserves_previous_model_category(source_app, target):
    at, engine = source_app
    value = "MetalParts (experimental)"
    at.run().selectbox("model_category").set_value(value).run()
    manual_mode(at)
    upload(at)
    if target == "Compare":
        button(at, "Compare").click().run()
    else:
        at.toggle("manual_mode").set_value(False).run()
    assert not at.exception and at.selectbox("model_category").value == value
    assert "manual_entry_id" not in at.session_state and not at.file_uploader[0].value
    assert not manual.cases(engine.root)
