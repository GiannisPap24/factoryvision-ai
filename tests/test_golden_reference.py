"""Synthetic matte plate calibration, consent and lifecycle."""

from dataclasses import replace
from io import BytesIO

import numpy as np
import pytest
from PIL import Image, ImageFilter
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_manual_inspection import frame
from test_manual_inspection_ui import consent
from test_metal_surface import enter, field, identify, outcome, upload, visible
from test_review_app import button

from factoryvision.app import golden_ui as ui
from factoryvision.app import presentation
from factoryvision.inference import golden_reference as golden
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal

BASE = metal.Setup("Upload", 160, 120)
CHECK = "I verified the reference part, orientation, focus and absence of glare."


def plate(dx=0, dy=0, light=0):
    image = Image.new("RGB", (160, 120), (40 + light,) * 3)
    image.paste((175 + light,) * 3, (31 + dx, 29 + dy, 122 + dx, 90 + dy))
    image.paste((90 + light,) * 3, (42 + dx, 41 + dy, 65 + dx, 73 + dy))
    return image


def reference(image=None, setup=BASE, limits=None):
    return golden.create(
        image or plate(), setup, limits or golden.Limits(), permitted=True, confirmed=True
    )


@pytest.mark.parametrize("dx,dy", [(0, 0), (12, -6), (-14, 8), (1, -3)])
def test_signed_shift_and_inclusive_limits(dx, dy):
    setup = replace(BASE, roi=(5, 5, 95, 95))
    ref = reference(setup=setup, limits=golden.Limits(max(1, abs(dx), abs(dy)), 20, 0))
    result = golden.compare(ref, plate(dx, dy, 20), setup)
    assert result.offset == (dx, dy)
    assert not result.warnings
    assert result.current.reading.light == pytest.approx(ref.sample.reading.light + 20)
    assert result.current.reading.edge == ref.sample.reading.edge


def test_independent_change_limits_and_no_correction():
    ref = reference(limits=golden.Limits(2, 4, 1))
    image = plate(9, -6, -12).filter(ImageFilter.GaussianBlur(radius=1.5))
    result = golden.compare(ref, image, BASE)
    assert result.offset == (9, -6)
    assert result.warnings == (golden.MOVED, golden.LIGHT, golden.SOFT)
    assert result.current.reading == metal.measure(image, BASE)
    assert not golden.compare(reference(), image, BASE).warnings
    stronger = plate()
    stronger.paste("white", (42, 41, 65, 73))
    assert golden.SOFT not in golden.compare(ref, stronger, BASE).warnings


def test_inclusive_limit_with_fractional_means_and_single_pixel_overrun():
    image = Image.new("RGB", (160, 120), (11,) * 3)
    image.paste((175,) * 3, (31, 29, 122, 90))
    ref = reference(image, limits=golden.Limits(light=20))
    second = image.point(lambda level: level + 20)
    assert not golden.compare(ref, second, BASE).warnings
    second.putpixel((0, 0), (32,) * 3)
    assert golden.compare(ref, second, BASE).warnings == (golden.LIGHT,)


def test_no_matches_for_flat_unrelated_or_boundary():
    ref = reference()
    for other in (
        Image.new("RGB", plate().size),
        Image.fromarray(np.random.default_rng(42).integers(0, 256, (120, 160), dtype=np.uint8)),
        plate(32),
        plate(50),
    ):
        result = golden.compare(ref, other, BASE)
        assert result.offset is None and result.warnings == (golden.UNKNOWN,)


def test_refuse_flat_tiny_repeated_and_one_direction():
    for image in (
        Image.new("RGB", (160, 120)),
        Image.fromarray(np.indices((120, 160)).sum(0).astype("uint8") % 2 * 255),
        Image.fromarray(np.tile(np.arange(160, dtype="uint8"), (120, 1))),
        plate().resize((31, 32)),
    ):
        with pytest.raises(ValueError):
            reference(image, metal.Setup("Upload", *image.size))


@pytest.mark.parametrize("bad", [-1, 0.001, 256, True, "2", float("inf"), float("nan")])
def test_bad_limit(bad):
    with pytest.raises(ValueError):
        reference(limits=golden.Limits(light=bad))


def test_guard_permission_quality_and_setup():
    for allowed, known in [(True, False), (False, True), (1, True)]:
        with pytest.raises(ValueError, match="permission"):
            golden.create(plate(), BASE, golden.Limits(), permitted=allowed, confirmed=known)
    with pytest.raises(ValueError, match="quality"):
        reference(setup=replace(BASE, min_light=200))
    ref = reference()
    for change in (
        {"source": "Camera"},
        {"roi": (0, 1, 100, 100)},
        {"angle": 8},
        {"min_light": 5},
        {"height": 121},
    ):
        with pytest.raises(ValueError, match="Restore"):
            golden.compare(ref, plate(), replace(BASE, **change))
    with pytest.raises(ValueError, match="Restore"):
        golden.compare(ref, plate().resize((161, 120)), BASE)
    result = golden.compare(ref, plate(), BASE)
    assert result.current.digest == ref.sample.digest and result.offset is None


def test_thumbnail_keeps_no_metadata_or_surrounding_frame():
    image = plate().resize((1600, 1200))
    image.info["comment"] = "unused description"
    setup = metal.Setup("Upload", *image.size, (10, 0, 90, 100))
    ref = reference(image, setup)
    assert ref.sample.size == (256, 240)
    assert len(ref.sample.pixels) == 256 * 240
    assert not ref.sample.preview().info and ref.sample.preview().mode == "L"
    assert "description" not in repr(ref) and "pixels=" not in repr(ref)
    assert ref.sample.reading == metal.measure(image, setup)
    image.paste("red", (0, 0, 100, 1200))
    assert golden.compare(ref, image, setup).current.digest == ref.sample.digest
    result = golden.compare(ref, plate(8, -4).resize(image.size), setup)
    assert result.offset == (80, -40)


def changed_frame(dx=30):
    with Image.open(BytesIO(frame())) as source:
        target = Image.new("RGB", source.size, (33, 33, 33))
        target.paste(source, (dx, 0))
        data = BytesIO()
        target.save(data, format="PNG")
        return data.getvalue()


def pin(at):
    assert button(at, "Set golden reference").disabled
    field(at.checkbox, CHECK).check().run()
    button(at, "Set golden reference").click().run()
    assert not at.exception
    assert ui.STATE in at.session_state
    assert not any(w.label == "Manual outcome" for w in at.selectbox)


def test_permission_language_and_drift(source_app):
    at, engine = source_app
    enter(at.run())
    field(at.checkbox, CHECK).check().run()
    field(at.number_input, "Max shift per axis (px)").set_value(4.0).run()
    pin(at)
    reference = at.session_state[ui.STATE]
    assert reference.limits.shift == 4
    at.file_uploader[0].set_value(("new.png", changed_frame(), "image/png")).run()
    assert not at.checkbox("manual_ack").value
    assert not any(w.label == "Manual outcome" for w in at.selectbox)
    at.checkbox("manual_ack").check().run()
    assert not at.exception and any(w.value == golden.MOVED for w in at.warning)
    assert field(at.selectbox, "Manual outcome").options == [metal.UNABLE]
    switch(at, "el")
    assert any("Υπέρβαση ορίου" in w.value for w in at.warning)
    assert any("Εκτιμώμενη μετατόπιση" in w.value for w in at.markdown)
    switch(at, "en")
    assert at.session_state[ui.STATE] == reference
    identify(at)
    outcome(at, metal.UNABLE)
    consent(at).check().run()
    button(at, "Remove golden reference").click().run()
    assert ui.STATE not in at.session_state and ui.PIN in at.session_state
    assert field(at.selectbox, "Manual outcome").value is None
    assert not any(w.label == "Save manual case" for w in at.button)
    assert not store.cases(engine.root)


def test_different_setup_and_clear(source_app):
    at, _ = source_app
    enter(at.run())
    pin(at)
    upload(at, changed_frame())
    visible(at)
    outcome(at, metal.SUSPECT)
    consent(at).check().run()
    field(at.number_input, "Light angle above the plate (°)").set_value(42).run()
    assert any(w.value == golden.MISMATCH for w in at.warning)
    assert not any(w.label == "Manual outcome" for w in at.selectbox)
    assert not any(w.label == "Save manual case" for w in at.button)
    upload(at, b"invalid")
    assert at.error and ui.STATE in at.session_state
    button(at, "Clear manual inspection").click().run()
    assert ui.STATE not in at.session_state and ui.PIN not in at.session_state


def test_session_reference_excluded_from_case(source_app):
    at, engine = source_app
    enter(at.run())
    pin(at)
    ref = at.session_state[ui.STATE]
    upload(at, changed_frame())
    visible(at)
    outcome(at, metal.SUSPECT)
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    assert not at.exception
    (saved,) = store.cases(engine.root)
    assert saved.surface == metal.Assessment(ref.setup, metal.SUSPECT)
    assert ref.sample.pixels not in saved.surface.setup.encode()
    button(at, "Next manual inspection").click().run()
    assert at.session_state[ui.STATE] == ref
    upload(at, changed_frame(-8))
    assert field(at.selectbox, "Manual outcome").value is None
    at.selectbox("fv_plate_mode").set_value("Standard manual").run()
    assert ui.STATE not in at.session_state


def test_permission_required_and_bad_view(source_app):
    at, _ = source_app
    enter(at.run())
    at.checkbox("manual_ack").uncheck().run()
    assert not any(w.label == CHECK for w in at.checkbox)
    at.checkbox("manual_ack").check().run()
    field(at.number_input, "Min brightness").set_value(210.0).run()
    assert not any(w.label == CHECK for w in at.checkbox)
    assert ui.STATE not in at.session_state


def test_protected_operator_logout(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "operator", password)
    enter(at)
    pin(at)
    assert not any(b.label == "Save setup JSON" for b in at.get("download_button"))
    button(at, "Sign out of station").click().run()
    assert ui.STATE not in at.session_state


def test_shift_precision_and_range():
    setup = metal.Setup("Upload", 4096, 2048)
    assert golden.sampling(setup) == (16.0, 16.0, 16.0, 384.0)
    for bad in (0.0, 15.99, 384.01, 1000):
        with pytest.raises(ValueError):
            golden.Limits(shift=bad).validate(setup)
    for good in (16.0, 384.0):
        golden.Limits(shift=good).validate(setup)
    assert ui._signed(0.0001, 0) == ">+0.00"
    assert ui._signed(-2.004, 2) == "<-2.00"
    assert ui._signed(-2, 2) == "-2.00"
    assert ui._signed(1.0) == "+1.00"
    notice = presentation.navigation_notice(
        {ui.STATE: reference(), "manual_mode": True, "manual_entry_id": "draft"}
    )
    assert "golden reference" in notice and "unsaved observation" in notice


def test_dimensions_incompatible_and_source_switch(source_app):
    at, _ = source_app
    enter(at.run())
    pin(at)
    out = BytesIO()
    plate().save(out, "PNG")
    upload(at, out.getvalue())
    assert any("900 × 600" in w.value for w in at.warning)
    assert not any(w.label == "Manual outcome" for w in at.selectbox)
    at.radio("inspect_source").set_value("Camera").run()
    assert not at.exception and ui.STATE not in at.session_state
    jpg = BytesIO()
    plate().save(jpg, "JPEG")
    at.camera_input[0].set_value(("synthetic.jpg", jpg.getvalue(), "image/jpeg")).run()
    at.checkbox("manual_ack").check().run()
    pin(at)
    button(at, "Stop camera").click().run()
    assert ui.STATE not in at.session_state and not at.camera_input


def test_invalid_landmarks_do_not_replace_settings(source_app):
    at, _ = source_app
    enter(at.run())
    data = BytesIO()
    Image.fromarray(np.tile(np.arange(160, dtype="uint8"), (120, 1))).save(data, "PNG")
    upload(at, data.getvalue())
    field(at.checkbox, CHECK).check().run()
    button(at, "Set golden reference").click().run()
    assert any(w.value == golden.NO_ANCHOR for w in at.error)
    assert ui.STATE not in at.session_state and ui.PIN not in at.session_state
