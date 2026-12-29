"""Numerical, operator-recorded changes. No device, inference or stored images."""

import json
from importlib.resources import files
from xml.etree import ElementTree

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inference import encoded
from test_launch_readiness import source_app as source_app
from test_review_app import button

from factoryvision.inference import capture_probe
from factoryvision.inference.capture_series import Series


@pytest.mark.parametrize("category", ["Cashew", "MetalParts (experimental)"])
def test_camera_signal_only_mounts_with_its_native_camera(source_app, category):
    at, _ = source_app
    at.run().selectbox[0].set_value(category).run()
    at.selectbox("workspace_page").set_value("Image inspection").run()

    def observers():
        return [
            item
            for item in at.get("bidi_component")
            if item.proto.component_name == "camera_signal"
        ]

    def has_denial_prompt():
        return any('class="fv-denied-preview"' in item.proto.body for item in at.get("html"))

    assert not observers() and not has_denial_prompt()
    at.radio("inspect_source").set_value("Camera").run()
    (guard,) = observers()
    assert has_denial_prompt()
    assert guard.key == "camera_signal_" + at.camera_input[0].key.removeprefix("camera_")
    asset = files("factoryvision.app").joinpath("camera_signal.mjs")
    assert guard.proto.js_content == asset.read_text(encoding="utf-8")
    assert 'role="status"' in guard.proto.html_content
    assert 'aria-label="Browser-reported camera modes" hidden' in guard.proto.html_content
    for name in ("exposure", "manual", "focus"):
        assert f'data-mode="{name}"' in guard.proto.html_content
    assert not any(
        name in guard.proto.js_content
        for name in (
            "getUserMedia",
            "enumerateDevices",
            "applyConstraints",
            "deviceId",
            "groupId",
            "track.label",
            "setTriggerValue",
            "setStateValue",
            "drawImage",
            "toDataURL",
            "localStorage",
            "fetch(",
            "WebSocket",
        )
    )
    button(at, "Stop camera").click().run()
    assert not observers() and not at.camera_input and not has_denial_prompt()
    button(at, "Restart camera").click().run()
    (replacement,) = observers()
    assert has_denial_prompt()
    assert replacement.key != guard.key and at.camera_input[0].value is None
    at.radio("inspect_source").set_value("Upload").run()
    assert not observers() and not at.camera_input and not has_denial_prompt()
    assert not at.exception


def test_controlled_shifts_and_blur_against_reference():
    names = ("reference", "dim", "bright", "defocus")
    points = tuple(capture_probe.measure_condition(name) for name in names)
    series = Series(256, 256, points)
    changes = series.changes
    assert changes[0] == (0, 0)
    assert changes[1][0] < 0 < changes[2][0]
    assert changes[3][1] < 0
    data = json.loads(series.json_bytes("Upload"))
    assert set(data) == {
        "schema",
        "notice",
        "source",
        "width_px",
        "height_px",
        "reference_reading",
        "readings",
    }
    assert data["reference_reading"] == 1 and data["schema"] == "capture-readings-v1"
    for i, (row, (level, edge)) in enumerate(zip(data["readings"], points, strict=True), 1):
        assert row == {
            "reading": i,
            "mean_luma": level,
            "edge_contrast_rms": edge,
            "mean_luma_minus_reference": level - points[0][0],
            "edge_contrast_rms_minus_reference": edge - points[0][1],
        }


def test_one_pixel_edge_is_absent_and_source_cannot_include_filenames():
    series = Series(1, 1, ((10, None), (20, None)))
    assert series.changes == ((0, None), (10, None))
    record = json.loads(series.json_bytes("Camera"))["readings"][-1]
    assert (
        record["edge_contrast_rms"] is None and record["edge_contrast_rms_minus_reference"] is None
    )
    with pytest.raises(ValueError):
        series.json_bytes("customer-name.jpg")


@pytest.mark.parametrize(
    "width,height,points",
    [
        (1, 1, ((1, 0),)),
        (1, 2, ((1, None),)),
        (2, 2, ()),
        (4096, 4096, ((1, 2),)),
        (True, 20, ((0, 0),)),
        (0, 1, ((2, 0),)),
        (2, 3, ((0, 0),) * 21),
        (2, 3, ((0, 0, 1),)),
        (2, 3, ((float("nan"), 1),)),
        (2, 3, ((1, 256),)),
        (2, 3, ((True, 1),)),
        (3, 3, ((2, "file.jpg"),)),
    ],
)
def test_exclude_malformed_and_non_numeric_series(width, height, points):
    with pytest.raises(ValueError):
        Series(width, height, points)


@pytest.mark.parametrize("camera", [False, True])
def test_six_readings_preserve_series_and_keep_reset_actions_in_panel(source_app, camera):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    if camera:
        at.radio("inspect_source").set_value("Camera").run()

    def panels():
        return [panel for panel in at.expander if panel.label == "Manage reference"]

    levels = (46, 40, 41, 76, 77, 43)
    for index, value in enumerate(levels):
        widget = at.camera_input[0] if camera else at.file_uploader[0]
        payload = encoded(mode="L", size=(256, 256), color=value, fmt="JPEG")
        widget.set_value(("sample.jpg", payload, "image/jpeg")).run()
        if index == 0:
            assert not panels()
            button(at, "Use as reference").click().run()
            continue
        (manage,) = panels()
        assert not manage.proto.expanded
        assert [b.label for b in manage.button] == ["Replace reference", "Remove reference"]
        if index > 1:
            assert f"clears all {index} readings" in manage.warning[0].value
        button(at, "Record reading").click().run()
        assert not at.exception and button(at, "Record reading").disabled
        assert at.session_state["capture_series"] == tuple((n, 0) for n in levels[: index + 1])
    assert not at.checkbox("capture_order").value
    button(at, "Remove reference").click().run()
    assert not at.exception and not panels()
    assert "capture_series" not in at.session_state and "capture_order" not in at.session_state


@pytest.mark.parametrize("camera", [False, True])
def test_unrecorded_preview_undo_and_switch_chart(source_app, camera):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    if camera:
        at.radio("inspect_source").set_value("Camera").run()

    def upload(level):
        widget = at.camera_input[0] if camera else at.file_uploader[0]
        widget.set_value(
            (
                "sample.jpg",
                encoded(mode="L", size=(256, 256), color=level, fmt="JPEG"),
                "image/jpeg",
            )
        ).run()
        assert not at.exception

    upload(100)
    button(at, "Use as reference").click().run()
    assert not at.get("download_button")
    for level in (85, 115):
        upload(level)
        assert any("outside the recorded series" in c.value for c in at.caption)
        assert not any("Take another photo" in c.value for c in at.caption)
        button(at, "Record reading").click().run(timeout=30)
        assert not at.exception
    assert any("Brightness -15.00 at reading 2" in c.value for c in at.caption)
    assert [d.label for d in at.get("download_button")] == ["Download readings JSON"]
    next(t for t in at.toggle if t.label == "Chart changes from reference").set_value(True).run()
    assert not at.exception and button(at, "Record reading").disabled
    assert list(at.table[0].value["Change in brightness"]) == ["0.00", "-15.00", "+15.00"]
    assert list(at.table[0].value["Change in RMS"]) == ["0.00"] * 3
    upload(205)
    assert any("outside the recorded series" in c.value for c in at.caption)
    assert len(at.table[0].value) == 3
    button(at, "Undo last reading").click().run()
    assert len(at.table[0].value) == 2 and not button(at, "Record reading").disabled
    button(at, "Record reading").click().run()
    assert at.session_state["capture_series"] == ((100, 0), (85, 0), (205, 0))
    button(at, "Undo last reading").click().run()
    assert not button(at, "Record reading").disabled
    button(at, "Undo last reading").click().run()
    assert not at.exception and not at.get("download_button")
    assert at.session_state["capture_series"] == ((100, 0),)
    assert not any(b.label == "Undo last reading" for b in at.button)


@pytest.mark.parametrize("category", ["Cashew", "MetalParts (experimental)"])
def test_stop_camera_keeps_only_readings_until_fresh_restart(source_app, category):
    at, _ = source_app
    at.run().selectbox[0].set_value(category).run()
    at.selectbox("workspace_page").set_value("Image inspection").run()
    at.radio("inspect_source").set_value("Camera").run()
    original_key = at.camera_input[0].key
    for level in (64, 80):
        frame = encoded(mode="L", size=(640, 480), color=level, fmt="JPEG")
        at.camera_input[0].set_value(("test.jpg", frame, "image/jpeg")).run()
        button(at, "Use as reference" if level == 64 else "Record reading").click().run(timeout=30)
    at.checkbox[0].check().run()
    assert at.image and at.checkbox[0].value
    button(at, "Stop camera").click().run()
    assert not at.exception and not at.image and not at.camera_input and not at.file_uploader
    assert not at.checkbox[0].value and at.checkbox[0].disabled
    assert original_key not in at.session_state and "input_digest" not in at.session_state
    assert at.session_state["capture_series"] == ((64, 0), (80, 0))
    assert [d.label for d in at.get("download_button")] == ["Download readings JSON"]
    assert not any(b.label == "Record reading" for b in at.button)
    at.run()
    assert not at.camera_input
    button(at, "Restart camera").click().run()
    assert not at.exception and at.camera_input[0].key != original_key
    assert at.camera_input[0].value is None and not at.image
    assert not at.checkbox[0].value and not at.checkbox[0].disabled
    assert "capture_series" not in at.session_state and not at.get("download_button")
    assert all(b.disabled for b in at.button if b.label.startswith("Run "))


@pytest.mark.parametrize("action", ["source", "workspace", "category", "clear"])
def test_leave_stopped_preview_without_reopening_camera(source_app, action):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    at.radio("inspect_source").set_value("Camera").run()
    button(at, "Stop camera").click().run()
    assert not at.camera_input and at.session_state["camera_paused"]
    if action == "source":
        at.radio("inspect_source").set_value("Upload").run()
    elif action == "workspace":
        at.selectbox("workspace_page").set_value("Compare").run()
        at.selectbox("workspace_page").set_value("Image inspection").run()
    elif action == "category":
        at.selectbox[0].set_value("MetalParts (experimental)").run()
    else:
        button(at, "Clear image and results").click().run()
    assert not at.exception and not at.camera_input and not at.checkbox[0].disabled
    assert "camera_paused" not in at.session_state
    assert at.radio("inspect_source").value == "Upload" and at.file_uploader[0].value is None


def test_six_shot_comparison_distinguishes_the_reference_from_the_three_repeat_mean():
    levels = (98, 102, 106, 125, 131, 95)
    edges = (4, 5, 6, 8, 8, 6)
    series = Series(128, 128, tuple(zip(levels, edges, strict=True)))
    original = json.loads(series.json_bytes("Camera"))
    doc = json.loads(series.json_bytes("Camera", six_shot=True))
    assert doc["readings"] == original["readings"]
    assert doc["readings"][5]["mean_luma_minus_reference"] == -3
    assert doc["schema"] == "capture-six-shot-v1" and doc["source"] == "Camera"
    assert set(doc) == set(original) | {"protocol", "summary"}
    assert doc["protocol"]["baseline"] == [1, 2, 3]
    assert doc["protocol"]["changed"] == [4, 5]
    assert doc["protocol"]["return"] == 6
    assert doc["summary"]["mean_luma"] == {
        "baseline_min": 98,
        "baseline_max": 106,
        "baseline_mean": 102,
        "changed_mean": 128,
        "changed_minus_baseline": 26,
        "return_value": 95,
        "return_minus_baseline": -7,
        "return_position": "below",
    }
    assert doc["summary"]["edge_contrast_rms"]["return_position"] == "within"
    assert doc["summary"]["edge_contrast_rms"]["return_minus_baseline"] == 1
    with pytest.raises(ValueError):
        series.json_bytes("private.jpg", six_shot=True)


@pytest.mark.parametrize("count", [1, 3, 5, 7, 20])
def test_six_shot_requires_exact_length(count):
    series = Series(8, 8, ((10, 0),) * count)
    with pytest.raises(ValueError, match="exactly six"):
        series.json_bytes("Camera", six_shot=True)
    assert len(json.loads(series.json_bytes("Upload"))["readings"]) == count


@pytest.mark.parametrize(
    "last,position", [(19.999, "below"), (20, "within"), (21, "within"), (21.001, "above")]
)
def test_six_shot_uses_unrounded_endpoints_and_absent_edge(last, position):
    points = tuple((level, None) for level in (20, 20, 21, 100, 103, last))
    doc = json.loads(Series(1, 1, points).json_bytes("Upload", six_shot=True))
    assert doc["summary"]["edge_contrast_rms"] is None
    metric = doc["summary"]["mean_luma"]
    assert metric["return_position"] == position
    assert metric["baseline_mean"] == pytest.approx(61 / 3)
    assert metric["return_minus_baseline"] == pytest.approx(last - 61 / 3)


@pytest.mark.parametrize("change", ["dim", "bright", "defocus", "horizontal_motion"])
def test_six_shot_with_fixed_generated_targets(change):
    points = tuple(
        capture_probe.measure_condition(name)
        for name in ("reference",) * 3 + (change, change, "reference")
    )
    summary = Series(256, 256, points).six_shot()
    assert all(value.return_position == "within" for value in summary.values())
    if change in ("dim", "bright"):
        assert summary["mean_luma"].changed_minus_baseline == (-32 if change == "dim" else 32)
    else:
        assert summary["edge_contrast_rms"].changed_minus_baseline < 0


@pytest.mark.parametrize("camera", [True, False])
def test_six_shot_requires_operator_order_and_never_uses_unrecorded_preview(source_app, camera):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    if camera:
        at.radio("inspect_source").set_value("Camera").run()

    def frame(level):
        blob = encoded(mode="L", size=(640, 480) if camera else (1, 1), color=level, fmt="JPEG")
        widget = at.camera_input[0] if camera else at.file_uploader[0]
        widget.set_value(("sample.jpg", blob, "image/jpeg")).run()
        assert not at.exception

    def guidance():
        return " ".join(m.value for m in at.markdown)

    def summary():
        panel = next(
            e.proto.body
            for e in at.get("html")
            if e.proto.body.startswith('<div class="fv-trial-grid"')
        )
        return " ".join(ElementTree.fromstring(panel).itertext())

    def reports():
        return {d.label for d in at.get("download_button")}

    for i, level in enumerate((98, 102, 106, 125, 131, 95), 1):
        frame(level)
        assert f"Next · {i} of 6" in guidance()
        assert "capture_order" not in at.session_state
        button(at, "Use as reference" if i == 1 else "Record reading").click().run(timeout=30)
        assert not at.exception
    assert reports() == {"Download readings JSON"}
    assert not at.checkbox("capture_order").value
    assert any("Upload rehearsal" in c.value for c in at.caption) == (not camera)
    at.checkbox("capture_order").check().run()
    assert not at.exception
    assert "Return below initial range" in summary() and "Mean 128.00 (+26.00)" in summary()
    assert "Return 95.00 (-7.00)" in summary()
    assert ("Edge RMS Return within" in summary()) == camera
    assert any("Edge RMS unavailable" in c.value for c in at.caption) == (not camera)
    assert reports() == {"Download readings JSON", "Download six-shot JSON"}
    assert all(b.disabled for b in at.button if b.label.startswith("Run "))
    assert not at.checkbox[0].value
    frame(150)
    assert "Return 95.00 (-7.00)" in summary() and "capture_order" in at.session_state
    button(at, "Record reading").click().run()
    assert reports() == {"Download readings JSON"}
    assert any("exactly six readings" in c.value for c in at.caption)
    button(at, "Undo last reading").click().run()
    assert not at.checkbox("capture_order").value
    at.checkbox("capture_order").check().run()
    button(at, "Undo last reading").click().run()
    assert "Next · 6 of 6" in guidance() and "capture_order" not in at.session_state
    button(at, "Record reading").click().run()
    assert not at.checkbox("capture_order").value
    at.checkbox("capture_order").check().run()
    assert "Return above initial range" in summary()
    if camera:
        button(at, "Stop camera").click().run()
        assert "Download six-shot JSON" in reports() and not at.image
        button(at, "Restart camera").click().run()
    else:
        button(at, "Replace reference").click().run()
    assert not at.exception and "capture_order" not in at.session_state and not reports()
