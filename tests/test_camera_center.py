"""Only simulated controls and fabricated frames. AppTest never opens a browser."""

import json
from importlib.resources import files

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inference import encoded
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button


def centers(at):
    assert not at.exception
    return [c for c in at.get("bidi_component") if c.proto.component_name == "camera_center"]


@pytest.mark.parametrize("category", ["Cashew", "MetalParts (experimental)"])
def test_controls_follow_preview_only(source_app, category):
    at, _ = source_app
    at.run().selectbox[0].set_value(category).run()
    at.selectbox("workspace_page").set_value("Image inspection").run()
    assert not centers(at) and not at.camera_input
    at.radio("inspect_source").set_value("Camera").run()
    (center,) = centers(at)
    assert center.key == "camera_center_" + at.camera_input[0].key.removeprefix("camera_")
    assert json.loads(center.proto.json) == {"simulation": False, "greek": False}
    assert any(c.proto.component_name == "camera_signal" for c in at.get("bidi_component"))
    switch(at, "el")
    assert json.loads(centers(at)[0].proto.json) == {"simulation": False, "greek": True}
    switch(at, "en")
    at.camera_input[0].set_value(("sample.jpg", encoded(), "image/jpeg")).run()
    assert not centers(at)
    button(at, "Stop camera").click().run()
    assert not centers(at) and not at.camera_input
    button(at, "Restart camera").click().run()
    assert centers(at)[0].key != center.key
    at.radio("inspect_source").set_value("Upload").run()
    assert not centers(at)
    at.selectbox("workspace_page").set_value("Compare").run()
    assert not centers(at) and not at.camera_input


def test_rehearsal_is_local_and_isolated(source_app):
    at, _ = source_app
    button(at.run(), "Demo").click().run()
    (center,) = centers(at)
    assert center.key == "camera_center_rehearsal" and not at.camera_input
    assert json.loads(center.proto.json) == {"simulation": True, "greek": False}
    script = files("factoryvision.app").joinpath("camera_center.mjs").read_text(encoding="utf-8")
    assert center.proto.js_content == script
    assert not any(
        token in script
        for token in (
            "getUserMedia",
            "enumerateDevices",
            "deviceId",
            "groupId",
            "track.label",
            "setTriggerValue",
            "setStateValue",
            "drawImage",
            "toDataURL",
            "localStorage",
            "sessionStorage",
            "fetch(",
            "WebSocket",
            "innerHTML",
            "postMessage",
            "navigator.",
        )
    )
    switch(at, "el")
    assert any("Κέντρο ελέγχου κάμερας" in e.label for e in at.expander)
    assert not at.camera_input and "synthetic_demo" not in at.session_state
    switch(at, "en")
    button(at, "Generate synthetic demo").click().run()
    assert not centers(at) and not at.camera_input
    button(at, "Inspect").click().run()
    assert at.radio("inspect_source").value == "Upload" and not centers(at)
    assert button(at, "Run inspection").disabled
