"""Synthetic camera stability, frame recurrence and independent cost scenarios."""

import json
from dataclasses import replace
from decimal import Decimal

import numpy as np
import pytest
from test_app import app as app
from test_app import batch_open, run_button
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inference import encoded
from test_launch_readiness import source_app as source_app
from test_review_app import button, save

from factoryvision import two_view_demo
from factoryvision.domain.cost_scenario import Scenario
from factoryvision.inference import recipe
from factoryvision.inference.recurrence import count_regions, peak_cell, summarize_frame
from factoryvision.inference.review import Decision, json_bytes


@pytest.mark.parametrize(
    "model,category",
    [
        ("autoencoder", "cashew"),
        ("metalparts_autoencoder", "metalparts"),
        ("metalparts_feature_memory", "metalparts"),
    ],
)
def test_recipe_matches_only_the_current_verified_setup(model, category):
    values = dict(width=640, height=480, luma_mean=122.0, edge_contrast_rms=20.0)
    setup = recipe.current_setup(values, category, "Camera", model)
    code = recipe.encode(setup)
    assert len(code) <= recipe.MAX_LENGTH and len(setup["artifact"]) == 64
    assert recipe.compare(setup, code) == (0, 0)
    for field, value, reason in [
        ("recipe", 2, "unsupported"),
        ("category", "changed", "Category"),
        ("source", "Upload", "image source"),
        ("model", None, "Model"),
        ("artifact", "0" * 64, "Model"),
        ("catalog", "0" * 64, "Model"),
        ("width", 641, "dimensions"),
        ("height", 481, "dimensions"),
        ("contrast", None, "Invalid"),
        ("contrast", -1, "Invalid"),
        ("brightness", True, "Invalid"),
        ("brightness", 256, "Invalid"),
        ("width", True, "Invalid"),
        ("threshold", 0.1, "Invalid"),
    ]:
        with pytest.raises(ValueError, match=reason):
            recipe.compare(setup, recipe.encode({**setup, field: value}))
    for invalid in ("[]", "{", " " * 513, '{"recipe":1,' + code[1:], code.replace("122.0", "NaN")):
        with pytest.raises(ValueError, match="Invalid"):
            recipe.compare(setup, invalid)
    single = {**setup, "width": 1, "height": 1, "contrast": None}
    assert recipe.compare(single, recipe.encode(single)) == (0, None)


@pytest.mark.parametrize("category", ["Cashew", "MetalParts (experimental)"])
def test_preview_only_recipe_without_artifacts(source_app, category):
    at, _ = source_app
    at.run().selectbox[0].set_value(category).run()
    at.selectbox("workspace_page").set_value("Image inspection").run()

    def frame(level):
        blob = encoded(mode="L", size=(640, 480), color=level)
        at.file_uploader[0].set_value(("private-name.png", blob, "image/png")).run()

    frame(85)
    code = next(c.value for c in at.code if c.value.startswith('{"recipe"'))
    assert json.loads(code)["model"] is None and "private-name" not in code
    frame(120)
    at.text_input("recipe_check").set_value(code).run()
    assert any("Brightness +35.00" in item.value for item in at.caption)
    assert not at.exception and run_button(at).disabled and not at.checkbox[0].value
    assert "capture_reference" not in at.session_state and not at.get("download_button")
    at.radio("inspect_source").set_value("Camera").run()
    assert "recipe_check" not in at.session_state


def test_recipe_does_not_restore_model_or_consent(app):
    at, _ = app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    at.file_uploader[0].set_value(("frame.png", encoded(), "image/png")).run()
    code = next(c.value for c in at.code if c.value.startswith('{"recipe"'))
    assert json.loads(code)["model"] == at.multiselect("inspect_model").value[0]
    at.multiselect("inspect_model").set_value([]).run()
    at.text_input("recipe_check").set_value(code).run()
    assert any("Model differs" in w.value for w in at.warning)
    assert not at.exception and run_button(at).disabled and not at.checkbox[0].value
    assert not at.multiselect("inspect_model").value


def test_recipe_reports_all_conflicts_without_repeating_untrusted_text():
    values = dict(width=24, height=24, luma_mean=150, edge_contrast_rms=1)
    setup = recipe.current_setup(values, "cashew", "Upload", None)
    saved = dict(setup, width=12, model="private", source="Camera")
    with pytest.raises(ValueError) as error:
        recipe.compare(setup, recipe.encode(saved))
    reason = str(error.value)
    assert "private" not in reason
    assert all(term in reason for term in ("image source", "Model differs", "dimensions"))
    for bad in (dict(setup, height=0), dict(setup, category=[]), dict(setup, catalog=False)):
        with pytest.raises(ValueError, match="Invalid recipe"):
            recipe.compare(setup, recipe.encode(bad))
    with pytest.raises(ValueError, match="Invalid recipe"):
        recipe.compare(setup, None)


@pytest.mark.parametrize("reset", ["clear", "source", "workspace", "category", "stop"])
def test_setup_pin_survives_only_replacement_and_is_independent_of_readings(source_app, reset):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    camera = reset == "stop"
    if camera:
        at.radio("inspect_source").set_value("Camera").run()

    def frame(level, size=(128, 128)):
        widget = at.camera_input[0] if camera else at.file_uploader[0]
        data = encoded(mode="L", size=size, color=level, fmt="JPEG")
        widget.set_value(("secret.jpg", data, "image/jpeg")).run()
        assert not at.exception

    frame(60)
    button(at, "Pin current setup").click().run()
    code = at.session_state["pinned_setup"]
    assert "secret" not in code and json.loads(code)["brightness"] == 60
    assert "capture_series" not in at.session_state
    at.checkbox[0].check().run()
    frame(88)
    assert not at.checkbox[0].value and run_button(at).disabled
    assert any("Current minus pinned · Brightness +28.00" in c.value for c in at.caption)
    frame(64, (150, 128))
    assert any("Pinned setup · Image dimensions differ" in w.value for w in at.warning)
    assert not any("Current minus pinned" in c.value for c in at.caption)
    assert at.session_state["pinned_setup"] == code
    if reset == "clear":
        button(at, "Use as reference").click().run()
        button(at, "Unpin setup").click().run()
        assert "pinned_setup" not in at.session_state
        assert len(at.session_state["capture_series"]) == 1
        button(at, "Pin current setup").click().run()
        button(at, "Clear image and results").click().run()
    elif reset == "source":
        at.radio("inspect_source").set_value("Camera").run()
    elif reset == "workspace":
        at.selectbox("workspace_page").set_value("Reports").run()
    elif reset == "category":
        at.selectbox[0].set_value("MetalParts (experimental)").run()
    else:
        at.camera_input[0].set_value(None).run()
        assert any("Setup pinned" in c.value for c in at.caption)
        button(at, "Stop camera").click().run()
    assert not at.exception and "pinned_setup" not in at.session_state


def test_translation_requires_two_consistent_pins_and_separated_positions():
    motion = two_view_demo
    for displacement in (0, 3, 6):
        assert motion.compare(*motion.views("Moves with part", displacement)) == (
            "Alignment inconclusive",
            None,
        )
    a, b = motion.views("Moves with part", 80)
    assert motion.compare(a, b) == ("Consistent with part motion", (0, 80))
    for offset, result in [
        (3, "Consistent with a fixed frame position"),
        (4, "Ambiguous movement"),
        (77, "Consistent with part motion"),
    ]:
        assert motion.compare(a, motion.diagram(80, offset))[0] == result
    changed = b.copy()
    changed[100:] = 0
    assert motion.compare(a, changed) == ("Alignment unavailable", None)
    changed[100:] = a[100:]
    assert motion.compare(a, changed) == ("Alignment inconclusive", None)
    with pytest.raises(ValueError):
        motion.views("Moves with part", 81)


def test_two_views_are_opt_in_and_keep_demo_records_separate(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    demo = at.session_state["synthetic_demo"]
    assert at.radio("demo_motion_case").value is None and len(at.image) == 8
    for case, message in zip(
        two_view_demo.CASES,
        (
            "Consistent with part motion",
            "Consistent with a fixed frame position",
            "No single mark to compare",
            "Ambiguous movement",
        ),
        strict=True,
    ):
        at.radio("demo_motion_case").set_value(case).run()
        assert not at.exception and len(at.image) == 16
        assert any(message in item.value for item in at.markdown)
        assert at.session_state["synthetic_demo"] is demo
        assert len(at.get("download_button")) == 4
    at.slider("demo_motion_shift").set_value(6).run()
    assert any("Alignment inconclusive" in item.value for item in at.markdown)
    button(at, "Generate synthetic demo").click().run()
    assert at.radio("demo_motion_case").value is None and len(at.image) == 8
    at.radio("demo_motion_case").set_value("Disappears").run()
    assert at.slider("demo_motion_shift").value == 48
    button(at, "Clear synthetic demo").click().run()
    assert not at.exception and not at.image and "demo_motion_case" not in at.session_state


@pytest.mark.parametrize("camera", [True, False])
def test_stability_series_tracks_only_explicit_same_size_readings(source_app, camera):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    if camera:
        at.radio("inspect_source").set_value("Camera").run()

    def frame(value, width=320):
        data = encoded(mode="L", size=(width, 256), color=value, fmt="JPEG")
        widget = at.camera_input[0] if camera else at.file_uploader[0]
        widget.set_value(("sample.jpg", data, "image/jpeg")).run()

    frame(64)
    button(at, "Use as reference").click().run()
    assert button(at, "Record reading").disabled
    frame(80)
    assert not button(at, "Record reading").disabled
    button(at, "Record reading").click().run(timeout=30)
    assert not at.exception and button(at, "Record reading").disabled
    at.checkbox[0].check().run()
    assert at.session_state["capture_series"] == ((64, 0), (80, 0))
    assert list(at.table[0].value["Brightness"]) == ["64.00", "80.00"]
    frame(96, 330)
    assert not any(b.label == "Record reading" for b in at.button)
    button(at, "Replace reference").click().run()
    assert at.session_state["capture_series"] == ((96, 0),)
    button(at, "Remove reference").click().run()
    assert "capture_series" not in at.session_state and not at.table
    button(at, "Use as reference").click().run()
    at.radio("inspect_source").set_value("Upload" if camera else "Camera").run()
    assert not at.exception and "capture_series" not in at.session_state


def test_legacy_capture_reference(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    at.session_state["capture_reference"] = {
        "width": 320,
        "height": 256,
        "luma_mean": 32,
        "edge_contrast_rms": 0.0,
    }
    at.run()
    assert not at.exception and at.session_state["capture_series"] == ((32, 0),)


def test_stability_bound_and_missing_contrast(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    for level in range(21):
        frame = encoded(mode="L", size=(1, 1), color=level)
        at.file_uploader[0].set_value(("pixel.png", frame, "image/png")).run()
        if level == 0:
            button(at, "Use as reference").click().run()
        elif level < 20:
            button(at, "Record reading").click().run()
    assert not at.exception and len(at.session_state["capture_series"]) == 20
    assert at.session_state["capture_series"][-1] == (19, None)
    assert not any(b.label == "Record reading" for b in at.button)
    button(at, "Clear image and results").click().run()
    assert "capture_series" not in at.session_state


def test_region_count_geometry_duplicates_and_ties():
    raw = np.zeros((7, 11), dtype=np.float32)
    assert peak_cell(raw) is None
    raw[0, 0] = raw[1, 3] = 1
    assert peak_cell(raw) == 0
    raw[6, 10] = 1
    assert peak_cell(raw) is None
    original = np.zeros((64, 96, 3), dtype=np.uint8)
    ambiguous = summarize_frame(original, raw)
    raw[6, 10] = 2
    peak = summarize_frame(original + 1, raw)
    other = summarize_frame(original + 2, raw)
    summary = count_regions([peak, peak, other, ambiguous])
    assert summary.ambiguous == summary.duplicates == 1
    assert summary.counts == (0,) * 8 + (2,)
    assert peak.image_size == (96, 64) and peak.map_size == (11, 7)
    with pytest.raises(ValueError):
        count_regions([peak, replace(other, image_size=(64, 96))])
    raw[0, 0] = np.nan
    assert peak_cell(raw) is None
    assert peak_cell(np.ones((2, 4))) is None
    small = np.zeros((8, 8))
    small[5, 5] = 1
    assert peak_cell(small) == 8


def test_validated_batch_recurrence_and_export_separation(app, monkeypatch):
    first = encoded(color=120)
    at, engine = batch_open(app, monkeypatch, [first, first, encoded(color=125), b"bad"])
    original = engine.inspect
    calls = []

    def localized(*args):
        calls.append(True)
        spatial = np.zeros((128, 128), dtype=np.float32)
        spatial[70, 71] = 1
        return replace(original(*args), spatial=spatial)

    monkeypatch.setattr(engine, "inspect", localized)
    at.checkbox[0].check().run()
    run_button(at).click().run()
    assert not at.exception
    assert any("2 of 3 frames counted" in c.value for c in at.caption)
    assert any("Entries without a usable spatial result · 1" in c.value for c in at.caption)
    assert any("2 <small>100%</small>" in h.proto.body for h in at.get("html"))
    exports = at.session_state["batch_exports"]
    at.selectbox("workspace_page").set_value("Reports").run()
    at.number_input[0].set_value(2000).run()
    assert not at.exception and len(calls) == 3
    assert at.session_state["batch_exports"] is exports
    assert all(b"pixel_digest" not in blob for blob in (exports.json, exports.csv))


def test_costs_use_distinct_denominators_and_valid_bounds():
    example = Scenario(1000, *map(Decimal, ("2", "10", "1", "50", "2")))
    assert example.total == Decimal("119.60")
    assert example.missed == 2 and example.false_alarms == Decimal("9.8")
    assert replace(example, defect_percent=Decimal(0)).total == 20
    assert replace(example, defect_percent=Decimal(100)).total == 5000
    for change in (
        {"volume": 0},
        {"volume": True},
        {"miss_percent": Decimal("NaN")},
        {"alarm_percent": Decimal("100.01")},
        {"miss_cost": Decimal("-1")},
    ):
        with pytest.raises(ValueError):
            replace(example, **change)


def test_cost_scenario_without_batch_or_weights(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Reports").run()
    assert any("€119.60" in m.value for m in at.markdown)
    at.number_input[0].set_value(2000).run()
    assert any("€239.20" in m.value for m in at.markdown)
    assert not at.exception and not at.get("download_button")
    assert "batch_report" not in at.session_state


def test_timeline_filters_saved_revisions_without_changing_reviews(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    save(at, scope="demo", note="First observation")
    bundle = save(at, scope="demo", decision=Decision.AGREES_WITH_RESULT, note="Checked again")
    original = json_bytes(bundle.records)
    timeline = at.table[-1].value
    assert list(timeline["Revision"]) == [2, 1]
    assert list(timeline["Current"]) == [True, False]
    assert "First observation" not in timeline.to_string()
    filters = next(w for w in at.multiselect if w.label == "Filter by decision")
    filters.set_value([Decision.NEEDS_FURTHER_REVIEW.value]).run()
    assert list(at.table[-1].value["Revision"]) == [1]
    next(w for w in at.checkbox if w.label == "Current decisions only").check().run()
    assert any("No saved revisions" in c.value for c in at.caption)
    assert json_bytes(at.session_state["fv_review_demo_bundle"].records) == original
    button(at, "Clear synthetic demo").click().run()
    assert not at.exception and filters.key not in at.session_state
    assert not any(e.label == "Review timeline" for e in at.expander)
