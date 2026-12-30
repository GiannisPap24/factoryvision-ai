"""V3.3 presentation and input invariants with an artifact-free station."""

import re
from importlib.resources import files

import pytest
from test_app import entry
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import PAGES
from test_launch_readiness import source_app as source_app
from test_pixel_ui import large
from test_review_app import button
from test_ui_design import _contrast

from factoryvision.app import appearance, inspection_login, language
from factoryvision.inference import review


def assert_theme(at, value, locale="en"):
    assert not at.exception
    control = at.segmented_control("fv_change_appearance")
    assert control.value == value
    assert control.label == ("Color theme" if locale == "en" else "Χρωματικό θέμα")
    markup = "\n".join(el.proto.body for el in at.get("html"))
    assert f"document.documentElement.lang='{locale}'" in markup
    assert ("color-scheme:dark" in markup) == (value == "dark")


def change(at, value, locale="en"):
    at.segmented_control("fv_change_appearance").set_value(value).run()
    assert at.session_state[appearance.KEY] == value
    assert_theme(at, value, locale)


@pytest.mark.parametrize("page", PAGES)
def test_theme_and_language_are_independent(source_app, page):
    at, _ = source_app
    assert_theme(at.run(), "light")
    change(at, "dark")
    at.selectbox("workspace_page").set_value(page).run()
    assert_theme(at, "dark")
    switch(at, "el")
    assert_theme(at, "dark", "el")
    title = at.title[0].value
    change(at, "light", "el")
    assert at.title[0].value == title and at.selectbox("workspace_page").value == page
    switch(at, "en")
    assert_theme(at, "light")


def test_two_sessions_have_separate_preferences(source_app):
    first, engine = source_app
    second = type(first).from_function(entry, args=(engine,), default_timeout=10)
    change(first.run(), "dark")
    assert_theme(second.run(), "light")
    switch(second, "el")
    assert_theme(second, "light", "el")
    assert_theme(first.run(), "dark")


@pytest.mark.parametrize(
    "role", ["admin", "operator", "reader", "supervisor", "researcher", "blind"]
)
def test_handover_only_keeps_display_preferences(source_app, station, role):
    at, _ = source_app
    _, password = station
    change(at.run(), "dark")
    if role == "blind":
        at.checkbox("fv_blind_mode").check()
        sign_in(at, "operator", password)
        assert not at.file_uploader and "workspace_page" not in at.session_state
    else:
        sign_in(at, role, password)
    assert_theme(at, "dark")
    session = at.session_state[inspection_login._SESSION]
    permissions = {b.label for b in at.button}
    change(at, "light")
    assert session == at.session_state[inspection_login._SESSION]
    assert permissions == {b.label for b in at.button}
    switch(at, "el")
    change(at, "dark", "el")
    button(at, "Αποσύνδεση από τον σταθμό").click().run()
    assert_theme(at, "dark", "el")
    assert inspection_login._SESSION not in at.session_state
    assert password not in repr(at.session_state.to_dict())
    assert not at.file_uploader and not at.table
    assert at.title[0].value == "Σύνδεση στον σταθμό"


def test_step_without_drag_preserves_full_input_and_stops_at_edges(source_app):
    at, _ = source_app
    data = large()
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    at.file_uploader[0].set_value(("synthetic.png", data, "image/png")).run()
    at.checkbox("cashew_ack").check().run()
    digest = at.session_state["input_digest"]
    assert button(at, "Pixel detail").proto.shortcut == "alt+i"
    button(at, "Pixel detail").click().run()
    button(at, "Right").click().run()
    button(at, "Down").click().run()
    change(at, "dark")
    switch(at, "el")
    assert at.button("fv_pixel_button").proto.shortcut == "alt+i"
    assert any("X 761–1016" in s and "Y 213–468" in s for i in at.image for s in i.captions)
    button(at, "Αριστερά").click().run()
    button(at, "Πάνω").click().run()
    change(at, "light", "el")
    assert any("X 760–1015" in s and "Y 212–467" in s for i in at.image for s in i.captions)
    at.slider[0].set_value(0)
    at.slider[1].set_value(425).run()
    assert button(at, "Αριστερά").disabled and button(at, "Κάτω").disabled
    assert at.file_uploader[0].value.getvalue() == data
    assert digest == at.session_state["input_digest"]
    assert at.checkbox("cashew_ack").value
    assert button(at, "Εκτέλεση επιθεώρησης").disabled
    button(at, "Αφαίρεση εικόνας και αποτελεσμάτων").click().run()
    assert not at.exception and not at.image
    assert not any(key.startswith("fv_pixel_") for key in at.session_state.to_dict())


def test_pixel_shortcut_and_fixed_axis_survive_theme_change(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    at.file_uploader[0].set_value(("wide.png", large(), "image/png")).run()
    button(at, "Pixel detail").click().run()
    # The 1777 × 681 frame still allows horizontal movement at this size.
    at.select_slider("fv_pixel_size").set_value(1024).run()
    for theme in ("dark", "light"):
        change(at, theme)
        assert not at.slider[0].disabled
        assert at.slider[1].disabled and at.slider[1].value == 0
        assert button(at, "Up").disabled and button(at, "Down").disabled
        assert button(at, "Back to preview").proto.shortcut == "alt+i"
        assert button(at, "Run inspection").disabled


def test_dark_mode_preserves_unsaved_demo_and_export(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    note = next(s for s in at.text_area if s.label == "Review note (optional)")
    original = review.json_bytes(at.session_state["fv_review_demo_bundle"].records)
    note.set_value("Πλευρά Β").run()
    for value in ("dark", "light"):
        change(at, value)
        assert at.text_area(note.key).value == "Πλευρά Β"
        assert review.json_bytes(at.session_state["fv_review_demo_bundle"].records) == original


def test_dark_contrast_and_media_boundaries():
    css = files("factoryvision.app").joinpath("dark.css").read_text(encoding="utf-8").strip()
    assert css.startswith("<style>") and css.endswith("</style>")
    assert not re.search(r"filter:|mix-blend-mode|url\(|@import|<script", css)
    colors = dict(re.findall(r"--palette-(\w+):(#[0-9A-Fa-f]{6});", css))
    for background in ("canvas", "workspace", "surface", "surfaceSecondary", "diagnostic"):
        for text in ("text", "muted", "primary"):
            assert _contrast(colors[text], colors[background]) >= 4.5, (text, background)
        for indicator in ("control", "focusLight"):
            assert _contrast(colors[indicator], colors[background]) >= 3, (indicator, background)
    for name in ("disabled", "warning", "info", "error", "success", "hover"):
        assert _contrast(colors[name], colors[name + "Bg"]) >= 4.5
    assert _contrast(colors["hover"], colors["selected"]) >= 4.5
    assert _contrast(colors["focusLight"], colors["selected"]) >= 3


@pytest.mark.parametrize("page", ["Image inspection", "Compare", "Batch inspection"])
def test_accessible_upload_keeps_native_widget_and_uses_only_static_script(source_app, page):
    """AppTest verifies the payload boundary. Actual accessible names need a browser."""
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value(page).run()
    script = (
        files("factoryvision.app").joinpath("widget_accessibility.js").read_text(encoding="utf-8")
    )
    key = at.file_uploader[0].key
    upload = ("private-fixture.png", large(), "image/png")
    native_label = at.file_uploader[0].label
    batch = page == "Batch inspection"
    uploads = [upload, ("δοκιμή 02.png", large(), "image/png")] if batch else [upload]
    at.file_uploader[0].set_value(uploads if batch else upload).run()
    for locale in ("el", "en"):
        switch(at, locale)
        action = at.file_uploader(key)
        assert action.label and (action.label == native_label) == (locale == "en")
        selected = action.value if batch else [action.value]
        assert [(item.name, item.getvalue()) for item in selected] == [
            (name, data) for name, data, _ in uploads
        ]
        scripts = [el.proto.body for el in at.get("html") if el.proto.body.startswith("<script>")]
        assert f"<script>document.documentElement.lang='{locale}';\n{script}</script>" in scripts
        assert all(name not in body for name, _, _ in uploads for body in scripts)


def test_catalog_metrics_retain_values_and_source_through_display_changes(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Model Catalog").run()
    selected = at.selectbox("registry_evidence").value
    rows = at.table[1].value
    assert len(rows.index) == 4 and len(rows.columns) == 5
    for theme, locale in (("dark", "el"), ("light", "en")):
        switch(at, locale)
        change(at, theme, locale)
        current = at.table[1].value
        assert at.selectbox("registry_evidence").value == selected
        assert current.shape == rows.shape
        # Greek uses a decimal comma and translates metric names, including locators.
        expected = [n.replace(".", ",") if locale == "el" else n for n in rows["Value"]]
        assert current.iloc[:, 1].tolist() == expected
        assert current.iloc[:, 3].tolist() == rows["Evidence source"].tolist()
        assert current.iloc[:, 4].tolist() == [
            language.translate(value) if locale == "el" else value
            for value in rows["Source location"]
        ]
