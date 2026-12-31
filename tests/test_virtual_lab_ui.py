"""Exercise the real workbench with synthetic frames and unavailable models."""

from streamlit.testing.v1 import AppTest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_manual_inspection import add
from test_review_app import button

from factoryvision import virtual_lab as lab
from factoryvision.app import virtual_lab_ui as ui
from factoryvision.inference import inspection_history, manual_store, visual_store


def open_lab(at: AppTest, page="Demo"):
    button(at.run(), page).click().run()
    button(at, "Virtual Inspection Lab").click().run()
    assert not at.exception and at.title[0].value == "Virtual Inspection Lab"
    assert not at.camera_input and not at.get("file_uploader")
    assert not at.get("download_button")
    return at


def test_inspect_entry_is_separate_and_local(source_app):
    at, engine = source_app
    open_lab(at, "Inspect")
    assert at.session_state["workspace_page"] == "Synthetic demo"
    assert at.session_state["fv_lab_recipe"] == lab.Recipe()
    assert "synthetic_demo" not in at.session_state
    assert "manual_entry_id" not in at.session_state
    assert not any(b.label == "Run inspection" for b in at.button)
    at.selectbox("fv_lab_scene").select("Mixed marks").run()
    at.checkbox("fv_lab_guide").check().run()
    assert not at.exception
    at.slider("fv_lab_dx").set_value(15).run()
    assert any("Estimated (15, 0)" in c.value for c in at.caption)
    at.radio("fv_lab_view").set_value("Difference map").run()
    assert any("Overlap" in c.value for c in at.caption)
    before = at.session_state["fv_lab_recipe"]
    switch(at, "el")
    assert at.session_state["fv_lab_recipe"] == before
    assert at.title[0].value == "Εικονικό εργαστήριο επιθεώρησης"
    assert any("Πλέγμα σύγκρισης" in c.value for c in at.caption)
    switch(at, "en")
    at.radio("fv_lab_view").set_value("Clean reference").run()
    assert any("Same finish" in c.value for c in at.caption)
    button(at, "Close lab").click().run()
    assert not at.exception and ui.OPEN not in at.session_state
    assert at.title[0].value == "Synthetic Demo"
    button(at, "Inspect").click().run()
    assert button(at, "Run inspection").disabled
    assert at.radio("inspect_source").value == "Upload"
    assert "input_digest" not in at.session_state
    assert not list(engine.root.iterdir())


def test_identical_and_uncertain_frames_reset(source_app):
    at, _ = source_app
    open_lab(at)
    at.selectbox("fv_lab_scene").select("Clean plate").run()
    assert at.slider("fv_lab_width").disabled and at.checkbox("fv_lab_guide").disabled
    at.radio("fv_lab_view").set_value("Difference map").run()
    assert any("Identical" in c.value for c in at.info)
    at.radio("fv_lab_view").set_value("Measure a scratch").run()
    assert any("Select a scratch" in c.value for c in at.info)
    at.radio("fv_lab_view").set_value("Difference map")
    at.selectbox("fv_lab_scene").select("Single scratch")
    at.selectbox("fv_lab_texture").select(lab.TEXTURES[-1])
    at.slider("fv_lab_light").set_value(50)
    at.slider("fv_lab_glare").set_value(100)
    at.slider("fv_lab_blur").set_value(4).run()
    assert any("Alignment uncertain" in c.value for c in at.warning)
    at.number_input("fv_lab_seed").set_value(9999).run()
    button(at, "Next specimen").click().run()
    assert at.number_input("fv_lab_seed").value == 1
    button(at, "Reset experiment").click().run()
    assert not at.exception and at.session_state["fv_lab_recipe"] == lab.Recipe()
    assert at.radio("fv_lab_view").value == "Specimen"
    at.selectbox("model_category").select("MetalParts (experimental)").run()
    assert ui.OPEN not in at.session_state and "fv_lab_recipe" not in at.session_state


def test_exact_trace_and_draft_invalidation(source_app):
    at, engine = source_app
    open_lab(at)
    at.slider("fv_lab_angle").set_value(0)
    at.radio("fv_lab_view").set_value("Measure a scratch").run()
    token = at.session_state[ui.DRAFT][0]
    for x in (36, 156):
        prefix = "manual_entry_line_" + token
        at.number_input(prefix + "x").set_value(x)
        at.number_input(prefix + "y").set_value(96)
        button(at, "Add point").click().run()
        assert not at.exception
    assert any("Length error +0.00 px" in m.value for m in at.markdown)
    assert any("numeric entry in the crop · (36, 96) → (156, 96)" in c.value for c in at.caption)
    assert any("Largest endpoint error 0.00 px" in c.value for c in at.caption)
    switch(at, "el")
    assert any("Σφάλμα μήκους" in m.value for m in at.markdown)
    switch(at, "en")
    at.toggle("fv_navigation_lock").set_value(True).run()
    assert button(at, "Close lab").disabled
    at.toggle("fv_navigation_lock").set_value(False).run()
    at.slider("fv_lab_noise").set_value(7).run()
    assert at.session_state[ui.DRAFT][0] != token and not at.session_state[ui.DRAFT][2]
    assert not any("Length error" in m.value for m in at.markdown)
    at.selectbox("fv_lab_scene").select("Three scratches").run()
    at.selectbox("fv_lab_pick").select(2).run()
    assert at.session_state[ui.DRAFT][0].endswith("_2_")
    button(at, "Overview").click().run()
    assert ui.OPEN not in at.session_state and ui.DRAFT not in at.session_state
    assert not list(engine.root.iterdir())


def test_scratch_choice_survives_view_changes_without_touching_saved_work(source_app):
    at, engine = source_app
    root = engine.root
    add(root)
    before = manual_store.cases(root)
    open_lab(at)
    at.selectbox("fv_lab_scene").select("Three scratches")
    at.radio("fv_lab_view").set_value("Measure a scratch").run()
    at.selectbox("fv_lab_pick").select(2).run()
    token = at.session_state[ui.DRAFT][0]
    at.number_input("manual_entry_line_" + token + "x").set_value(85)
    at.number_input("manual_entry_line_" + token + "y").set_value(83)
    button(at, "Add point").click().run()
    at.radio("fv_lab_view").set_value("Clean reference").run()
    at.radio("fv_lab_view").set_value("Measure a scratch").run()
    assert not at.exception and at.selectbox("fv_lab_pick").value == 2
    assert at.session_state[ui.DRAFT][0] == token
    assert at.session_state[ui.DRAFT][2] == ((85, 83),)
    button(at, "Next specimen").click().run()
    assert not at.session_state[ui.DRAFT][2]
    assert at.selectbox("fv_lab_pick").value == 0
    button(at, "Reset experiment").click().run()
    assert at.session_state["fv_lab_recipe"] == lab.Recipe()
    assert ui.DRAFT not in at.session_state and not at.checkbox("fv_lab_guide").value
    button(at, "Close lab").click().run()
    assert not at.exception and manual_store.cases(root) == before
    assert not inspection_history.browse(root).runs and not visual_store.inventory(root).entries
