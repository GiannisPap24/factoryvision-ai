"""Synthetic-only tests for the V1.2 visualization and its separation from evidence."""

from dataclasses import replace
from io import BytesIO

import numpy as np
import pytest
from PIL import Image, ImageColor
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_golden_reference import BASE, changed_frame, pin, plate, reference
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_manual_inspection_ui import consent
from test_metal_surface import enter, field, outcome, upload, visible
from test_review_app import button

from factoryvision.inference import golden_reference as golden
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal
from factoryvision.inference import surface_difference as diff

MODE = "Difference view"
OPACITY = "Overlay opacity (%)"
MEDIAN = "Subtract median brightness change"


@pytest.mark.parametrize("dx,dy", [(0, 0), (12, -6), (-14, 8), (9, 6), (-9, -6)])
@pytest.mark.parametrize("light", [-16, 20])
def test_overlap_current_coordinates_and_uniform_offset(dx, dy, light):
    ref = reference()
    image = plate(dx, dy, light)
    image.paste((50 + light,) * 3, (75 + dx, 55 + dy, 78 + dx, 71 + dy))
    before = image.tobytes()
    result = golden.compare(ref, image, BASE)
    data = diff.build(result)
    assert result.grid_shift == (dx, dy)
    assert data.coverage == pytest.approx((160 - abs(dx)) * (120 - abs(dy)) / 192)
    assert data.median == light
    raw = data.view()
    assert raw.correction == 0
    assert raw.magnitude[55 + dy, 75 + dx] == abs(light - 125)
    adjusted = data.view(compensate=True)
    assert adjusted.correction == light
    assert adjusted.mean == pytest.approx(125 * 48 / ((160 - abs(dx)) * (120 - abs(dy))))
    assert adjusted.peaks() == ((0, 0, 0), (0, 125, 0), (0, 0, 0))
    assert adjusted.magnitude[55 + dy, 75 + dx] == 125
    assert adjusted.magnitude[55 + dy, 74 + dx] == 0
    yy, xx = np.indices((120, 160))
    excluded = (xx < dx) | (xx >= 160 + dx) | (yy < dy) | (yy >= 120 + dy)
    assert np.array_equal(np.isnan(adjusted.magnitude), excluded)
    shaded = np.asarray(adjusted.render(75))
    if excluded.any():
        assert set(np.unique(shaded[excluded])) == {76, 158}
    assert image.tobytes() == before and ref == reference()
    assert result.current.reading == metal.measure(image, BASE)


def test_offset_grid_and_fixed_inspection_area():
    setup = metal.Setup("Upload", 1600, 1200, roi=(10, 0, 90, 100))
    ref = reference(plate().resize((1600, 1200)), setup)
    frame = plate(8, -4).resize((1600, 1200))
    result = golden.compare(ref, frame, setup)
    assert result.offset == (80, -40)
    assert result.grid_shift == (16, -8)
    data = diff.build(result)
    assert data.signed.shape == (240, 256)
    frame.paste("red", (0, 0, 160, 1200))
    outside = diff.build(golden.compare(ref, frame, setup))
    np.testing.assert_equal(data.signed, outside.signed)


def test_absolute_scale_opacity_and_no_per_frame_rescaling():
    levels, palette = zip(*diff.STOPS, strict=True)
    values = np.array([levels], dtype=float)
    gray = np.full(values.shape, 127, dtype=np.uint8)
    view = diff.View(gray, values, 0)
    colors = np.asarray(view.render())[0]
    assert colors.tolist() == [list(ImageColor.getrgb(color)) for color in palette]
    assert np.all(np.asarray(view.render(0)) == 127)
    overlay = np.asarray(view.render(100))[0]
    assert np.all(overlay[0] == 127)
    assert np.array_equal(overlay[-1], colors[-1])
    small = diff.View(gray[:, :3], values[:, :3], 0)
    assert np.array_equal(np.asarray(small.render())[0], colors[:3])
    for invalid in (-1, 101, 2.5, True):
        with pytest.raises(ValueError):
            view.render(invalid)


def test_peak_boundaries_use_sample_centres():
    gray = np.zeros((256, 256), dtype=np.uint8)
    values = np.zeros(gray.shape)
    values[84, 84] = 10
    values[85, 85] = 30
    values[170, 170] = 20
    values[171, 171] = 15
    assert diff.View(gray, values, 0).peaks() == ((10, 0, 0), (0, 30, 0), (0, 0, 15))


def test_subtraction_does_not_wrap_or_clip_numbers():
    original = plate()
    original.putpixel((91, 52), (0,) * 3)
    original.putpixel((92, 52), (255,) * 3)
    current = plate(light=12)
    current.putpixel((91, 52), (255,) * 3)
    current.putpixel((92, 52), (0,) * 3)
    data = diff.build(golden.compare(reference(original), current, BASE))
    assert data.signed[52, 91:93].tolist() == [255, -255]
    corrected = data.view(compensate=True)
    assert corrected.peaks()[1][1] == 267
    assert corrected.render().getpixel((92, 52)) == ImageColor.getrgb(diff.STOPS[-1][1])


def test_no_map_on_unknown_repeated_or_poor_comparison():
    ref = reference()
    assert diff.build(golden.compare(ref, plate(), BASE)) is None
    assert diff.build(golden.compare(ref, Image.new("RGB", plate().size), BASE)) is None
    result = golden.compare(reference(limits=golden.Limits(2)), plate(12), BASE)
    assert result.warnings == (golden.MOVED,) and diff.build(result) is None
    profile = replace(BASE, max_light=100)
    bright = golden.compare(reference(setup=profile), plate(light=30), profile)
    assert bright.current.reading.flags == (metal.HIGH,)
    assert bright.offset == (0, 0) and diff.build(bright) is None
    ok = golden.compare(ref, plate(1), BASE)
    assert diff.build(replace(ok, grid_shift=(32, 0))) is None
    assert diff.build(replace(ok, current=replace(ok.current, size=(160, 90)))) is None


def has_map(at):
    assert not at.exception
    return any(r.label == MODE for r in at.radio)


def test_view_controls_preserve_manual_state_and_crop(source_app):
    at, engine = source_app
    enter(at.run())
    assert not has_map(at)
    pin(at)
    assert not has_map(at)
    payload = changed_frame()
    upload(at, payload)
    assert has_map(at)
    visible(at)
    outcome(at, metal.SUSPECT)
    consent(at).check().run()
    field(at.slider, OPACITY).set_value(0).run()
    assert any("Grayscale only" in c.value for c in at.caption)
    field(at.slider, OPACITY).set_value(50).run()
    field(at.checkbox, MEDIAN).check().run()
    field(at.radio, MODE).set_value("Map only").run()
    assert field(at.slider, OPACITY).disabled
    switch(at, "el")
    assert field(at.radio, "Προβολή διαφορών").value == "Map only"
    assert any("Αφαιρέθηκαν" in c.value for c in at.caption)
    switch(at, "en")
    assert field(at.checkbox, MEDIAN).value
    assert field(at.slider, OPACITY).value == 50
    assert consent(at).value
    assert not store.cases(engine.root)
    button(at, "Save manual case").click().run()
    assert not has_map(at)
    (case,) = store.cases(engine.root)
    assert case.surface.outcome == metal.SUSPECT
    retained = store.load_crop(engine.root, case.key, case.version)
    with Image.open(BytesIO(payload)) as source:
        expected = store.region(source, case.box)
        assert retained.size == expected.size and retained.tobytes() == expected.tobytes()
    button(at, "Next manual inspection").click().run()
    upload(at, changed_frame(-25))
    assert field(at.radio, MODE).value == "Overlay"
    assert not field(at.checkbox, MEDIAN).value
    assert field(at.slider, OPACITY).value == 75
    button(at, "Remove golden reference").click().run()
    assert not has_map(at)


def test_map_requires_permission_valid_setup_and_fresh_frame(source_app):
    at, _ = source_app
    enter(at.run())
    field(at.number_input, "Max shift per axis (px)").set_value(15.0).run()
    pin(at)
    upload(at, changed_frame(10))
    assert has_map(at)
    field(at.checkbox, MEDIAN).check().run()
    at.checkbox("manual_ack").uncheck().run()
    assert not has_map(at)
    at.checkbox("manual_ack").check().run()
    assert has_map(at)
    field(at.number_input, "Light angle above the plate (°)").set_value(40).run()
    assert not has_map(at)
    upload(at, changed_frame(32))
    assert not has_map(at)
    assert any(w.value == golden.MOVED for w in at.warning)
    assert field(at.selectbox, "Manual outcome").options == [metal.UNABLE]
    upload(at, changed_frame(-11))
    assert has_map(at) and not field(at.checkbox, MEDIAN).value
    button(at, "Clear manual inspection").click().run()
    assert not has_map(at)


def test_tiny_difference_has_nonzero_readout(source_app):
    at, _ = source_app
    enter(at.run())
    frame = plate()
    raw = BytesIO()
    frame.save(raw, "PNG")
    upload(at, raw.getvalue())
    pin(at)
    frame.putpixel((91, 52), (176,) * 3)
    modified = BytesIO()
    frame.save(modified, "PNG")
    upload(at, modified.getvalue())
    assert has_map(at)
    assert any("Mean difference <0.001" in c.value for c in at.caption)
    switch(at, "el")
    assert any("Μέση διαφορά <0,001" in c.value for c in at.caption)
