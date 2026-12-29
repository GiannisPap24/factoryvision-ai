"""Only the Overview's two generated PNGs travel with the page."""

import io
from base64 import b64decode

import pytest
from PIL import Image
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_review_app import button

from factoryvision.demo import build_demo


def embedded_png(url):
    assert url.startswith("data:image/png;base64,")
    return b64decode(url.split(",", 1)[1], validate=True)


@pytest.mark.parametrize("category", ["Cashew", "MetalParts (experimental)"])
def test_overview_has_no_transient_media_or_shared_uploads(source_app, category):
    app, _ = source_app
    app.run().selectbox[0].set_value(category).run()
    originals = build_demo().images
    prefix = "MetalParts " if category.startswith("MetalParts") else ""
    run = f"Run {prefix}inspection"
    for _ in range(2):
        images = [i for element in app.image for i in element.proto.imgs]
        assert not app.exception and len(images) == 8
        for offset, raw in zip((0, 4), originals, strict=True):
            preview, *others = images[offset : offset + 4]
            assert all(embedded_png(i.url) == raw for i in others)
            with (
                Image.open(io.BytesIO(raw)) as original,
                Image.open(io.BytesIO(embedded_png(preview.url))) as small,
            ):
                assert small.size == (96, 80)
                assert (
                    small.tobytes()
                    == original.resize(small.size, Image.Resampling.BILINEAR).tobytes()
                )
        assert "synthetic_demo" not in app.session_state
        button(app, "Open Inspect").click().run()
        assert not app.exception and not app.image and button(app, run).disabled
        app.file_uploader[0].set_value(("sample.png", originals[0], "image/png")).run()
        assert not app.exception and len(app.image) == 4
        assert all(not i.url.startswith("data:") for e in app.image for i in e.proto.imgs)
        assert button(app, run).disabled
        button(app, f"Clear {prefix}image and results").click().run()
        assert not app.exception and not app.image
        button(app, "Overview").click().run()
