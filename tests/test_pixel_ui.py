"""Source detail is local to one displayed frame, even when no model is installed."""

from io import BytesIO

import pytest
from PIL import Image
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_reinspection import picture
from test_reinspection_ui import find
from test_review_app import button

from factoryvision.app import pixel_ui


def large():
    buffer = BytesIO()
    Image.new("RGB", (1777, 681), "blue").save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.mark.parametrize("metal", [True, False])
def test_pre_run_detail_at_both_edges_and_replacement(source_app, metal):
    at, _ = source_app
    at.run()
    if metal:
        at.selectbox[0].set_value("MetalParts (experimental)").run()
    at.selectbox("workspace_page").set_value("Image inspection").run()
    assert not any(w.label == "Pixel detail" for w in at.button)
    at.file_uploader[0].set_value(("input.png", large(), "image/png")).run()
    assert not at.exception
    count = len(at.image)
    button(at, "Pixel detail").click().run()
    assert not at.exception and len(at.image) == count + 2
    assert at.session_state["fv_pixel_open"] and not at.checkbox[0].value
    assert find(at.slider, "X origin").value == 760 and find(at.slider, "Y origin").value == 212
    find(at.slider, "X origin").set_value(1521)
    find(at.slider, "Y origin").set_value(425).run()
    assert any("X 1521–1776" in text for image in at.image for text in image.captions)
    assert button(at, "Run MetalParts inspection" if metal else "Run inspection").disabled
    button(at, "Back to preview").click().run()
    assert not at.exception and len(at.image) == count
    button(at, "Pixel detail").click().run()
    at.file_uploader[0].set_value(("input.png", picture(), "image/png")).run()
    assert not at.exception and "fv_pixel_open" not in at.session_state
    assert button(at, "Pixel detail")
    button(at, "Pixel detail").click().run()
    at.selectbox("workspace_page").set_value("Compare").run()
    assert not at.exception and not any(
        k.startswith("fv_pixel_") for k in at.session_state.to_dict()
    )


def test_small_frame_clamps_both_axes(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Image inspection").run()
    out = BytesIO()
    Image.new("RGB", (9, 21), "white").save(out, format="PNG")
    at.file_uploader[0].set_value(("input.png", out.getvalue(), "image/png")).run()
    button(at, "Pixel detail").click().run()
    assert not at.exception
    assert find(at.slider, "X origin").disabled and find(at.slider, "Y origin").disabled
    button(at, "Clear image and results").click().run()
    assert not at.image and not at.exception


def test_context_is_bounded_and_never_annotates_original():
    image = Image.new("RGB", (2000, 1500), "white")
    view = pixel_ui._context(image, (0, 0, 500, 500))
    assert view.size == (320, 240) and view.getpixel((0, 0)) != (255, 255, 255)
    assert image.getpixel((0, 0)) == (255, 255, 255)
