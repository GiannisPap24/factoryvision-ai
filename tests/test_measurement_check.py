"""Only fabricated straight marks, distinct from physical bench evidence."""

import json
from dataclasses import replace
from math import hypot

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_golden_reference import pin
from test_inspection_access import station as station
from test_inspection_access_ui import labels, sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_manual_inspection import frame
from test_metal_surface import enter, field, upload
from test_review_app import button
from test_surface_annotation import point
from test_surface_measurement import verification

from factoryvision.app import annotation_ui
from factoryvision.app import measurement_check_ui as ui
from factoryvision.inference import manual_store
from factoryvision.inference import measurement_check as mc
from factoryvision.inference import metal_surface as metal
from factoryvision.inference import surface_measurement as met
from factoryvision.inference.surface_annotation import Annotation

SCALE = met.Scale(100, 10000, 50, 10000, True)
SETUP = metal.Setup("Upload", 400, 200, (10, 10, 90, 90))
BASE = mc.Check(SETUP, SCALE)
BOX = (25, 25, 75, 75)
SIZE = (200, 100)
STROKE = ((10, 10), (110, 10))


def started(check=BASE):
    return check.start(BOX, SIZE, "10,250", confirmed=True)


def complete(check):
    for n in (99, 100, 101):
        check = check.record(((10, 10), (10 + n, 10)))
    return check


def test_signed_error_sample_deviation_and_range_are_distinct():
    check = complete(started())
    (mark,) = check.marks
    assert mark.nominal_um == 10250 and check.current is None
    s = check.summary(mark)
    assert [v.length_mm for v in mark.samples] == pytest.approx((9.9, 10, 10.1))
    assert s.mean_mm == 10
    assert s.mean_error_mm == pytest.approx(-0.25)
    assert s.max_abs_error_mm == pytest.approx(0.35)
    assert s.range_mm == pytest.approx(0.2)
    assert s.sample_sd_mm == pytest.approx(0.1)
    assert s.max_midpoint_gap_mm == pytest.approx(0.1)
    assert mark.samples[1].mid_x_pct == pytest.approx(120.5 / 320 * 100)
    assert mark.samples[1].mid_y_pct == pytest.approx(40.5 / 160 * 100)
    assert ui._mm(0) == "0.000"
    assert ui._mm(-1e-5) == "≈ 0.000"


def test_reversal_and_different_locations_with_identical_lengths():
    a = started().record(STROKE).record(STROKE[::-1])
    b = a.record(((13, 14), (113, 14)))
    first, second, third = b.marks[0].samples
    assert first == second and first.length_mm == third.length_mm
    s = b.summary(b.marks[0])
    assert s.range_mm == s.sample_sd_mm == 0
    assert s.max_midpoint_gap_mm == pytest.approx(hypot(0.3, 0.8))
    assert a.current and len(a.current.samples) == 2 and not a.marks


def test_matches_actual_case_geometry_for_anisotropic_downsampling():
    setup = replace(SETUP, width=900, height=600)
    size = (256, 171)
    points = ((3, 8), (247, 103))
    check = mc.Check(setup, SCALE).start(BOX, size, "20.1", confirmed=True).record(points)
    result = met.measure(
        Annotation(points, scale=SCALE),
        size,
        (225, 150, 675, 450),
        metal.Assessment(setup, metal.SUSPECT),
    )
    sample = check.current.samples[0]
    assert sample.length_mm == result.millimetres.length
    assert sample.length_mm == pytest.approx(hypot(244 * 450 / 256 * 0.1, 95 * 300 / 171 * 0.2))
    assert sample.axis_deg == result.millimetres.angle
    assert (sample.mid_x_pct, sample.mid_y_pct) == result.position


@pytest.mark.parametrize(
    "change",
    [
        dict(nominal="nan"),
        dict(nominal="0"),
        dict(nominal="+1"),
        dict(nominal="1.0021"),
        dict(confirmed=1),
        dict(confirmed=False),
        dict(box=(9, 25, 75, 75)),
        dict(box=(0, 0, 100, 100)),
        dict(box=(25, 25, 70, 75)),
        dict(size=(256, 100)),
        dict(size=(200, 2)),
        dict(size=(3, 3)),
        dict(size=(200, 24)),
        dict(size=(5.0, 5)),
    ],
)
def test_no_unsafe_reference(change):
    with pytest.raises(ValueError):
        BASE.start(**(dict(box=BOX, size=SIZE, nominal="1.1", confirmed=True) | change))


@pytest.mark.parametrize(
    "points",
    [
        STROKE[:1],
        STROKE + ((115, 23),),
        (STROKE[0],) * 2,
        ((True, 8), (5, 5)),
        ((-1, 4), (2, 2)),
        ((0, 1), (3, 3)),
        ((3, 2), (199, 99)),
        ((3, 2), (45, 100)),
    ],
)
def test_two_interior_pixels_only(points):
    with pytest.raises(ValueError):
        started().record(points)


def test_locks_and_closed_report_allowlist():
    with pytest.raises(ValueError):
        started(replace(BASE, scale=replace(SCALE, verified=False)))
    for check in [BASE, started(), started().record(STROKE)]:
        with pytest.raises(ValueError):
            check.encode()
    with pytest.raises(ValueError):
        BASE.record(STROKE)
    with pytest.raises(ValueError):
        started(started())
    check = BASE
    for _ in range(9):
        check = complete(started(check))
    with pytest.raises(ValueError):
        started(check)
    with pytest.raises(ValueError):
        check.record(STROKE)
    with pytest.raises(ValueError):
        check.summary(started().current)
    report = json.loads(check.encode())
    assert set(report) == {
        "format",
        "scope",
        "frame_px",
        "roi_pct",
        "scale",
        "marks",
        "discarded_series",
    }
    assert (
        report["discarded_series"] == 0
        and "distinct physical marks not verified" in report["scope"]
    )
    with pytest.raises(ValueError):
        check.discard()
    assert report["format"] == "factoryvision.measurement-check.v1"
    assert report["scale"]["x_um"] == 10000
    assert len(report["marks"]) == 9
    for i, row in enumerate(report["marks"], 1):
        assert set(row) == {"number", "crop_pct", "crop_px", "nominal_um", "samples", "summary"}
        assert row["number"] == i and row["nominal_um"] == 10250
        assert row["summary"]["mean_error_mm"] == pytest.approx(-0.25)
        assert len(row["samples"]) == 3
        assert set(row["samples"][0]) == {
            "length_px",
            "length_mm",
            "axis_deg",
            "mid_x_pct",
            "mid_y_pct",
        }


def mode(at):
    enter(at)
    at.toggle("manual_entry_check_mode").set_value(True).run()
    assert "Save manual case" not in labels(at)
    assert not any(w.label == "Manual outcome" for w in at.selectbox)


def calibrate(at):
    for name, value in (
        ("Horizontal span (px)", 100),
        ("Horizontal distance (mm)", "10,0"),
        ("Vertical span (px)", 50),
        ("Vertical distance (mm)", "10.0"),
    ):
        field(at.text_input if isinstance(value, str) else at.number_input, name).set_value(value)
    at.run()
    assert not at.exception and not any(w.label == "Known length (mm)" for w in at.text_input)
    verification(at).check().run()


def known(at):
    field(at.text_input, "Known length (mm)").set_value("17,500").run()
    assert button(at, "Start three readings").disabled
    next(c for c in at.checkbox if "This mark is in focus" in c.label).check().run()


def begin(at):
    mode(at)
    calibrate(at)
    known(at)
    button(at, "Start three readings").click().run()
    assert not at.exception and at.session_state[ui.STATE].check.current


def triplet(at):
    for i in range(3):
        assert at.session_state[annotation_ui.DRAFT][2] == ()
        assert not any(s.value == "Repeatability results" for s in at.subheader)
        assert not any(s.label == "Known length (mm)" for s in at.text_input)
        assert not any(w.label == "Horizontal region (%)" for w in at.slider)
        point(at, 10, 10)
        point(at, 109 + i, 10)
        assert button(at, "Add point").disabled
        button(at, "Record reading").click().run()
        assert not at.exception
    assert annotation_ui.DRAFT not in at.session_state
    assert any(s.value == "Repeatability results" for s in at.subheader)


def test_independent_results_greek_multiple_marks_and_no_case(source_app):
    at, engine = source_app
    begin(at.run())
    point(at, 5, 5)
    point(at, 0, 25)
    assert any(w.value == mc.EDGE for w in at.warning)
    assert "Record reading" not in labels(at)
    button(at, "Clear line").click().run()
    triplet(at)
    check = at.session_state[ui.STATE].check
    assert check.summary(check.marks[0]).mean_mm == pytest.approx(450 / 256 * 10)
    assert any(w.label == "Download measurement check JSON" for w in at.get("download_button"))
    switch(at, "el")
    assert any(
        "Μέσο σφάλμα (mm)" in w.proto.body and "17,578" in w.proto.body for w in at.get("html")
    )
    assert any("Γνωστό μήκος 17,500 mm" in w.value for w in at.markdown)
    assert at.session_state[ui.STATE].check == check
    switch(at, "en")
    button(at, "Check another mark").click().run()
    button(at, "Return to results").click().run()
    assert at.session_state[ui.STATE].check == check
    button(at, "Check another mark").click().run()
    known(at)
    button(at, "Start three readings").click().run()
    point(at, 20, 20)
    point(at, 60, 30)
    button(at, "Record reading").click().run()
    point(at, 11, 11)
    button(at, "Discard current mark").click().run()
    assert annotation_ui.DRAFT not in at.session_state
    remaining = at.session_state[ui.STATE].check
    assert remaining == replace(check, discarded=1)
    assert json.loads(remaining.encode())["discarded_series"] == 1
    button(at, "Check another mark").click().run()
    field(at.slider, "Horizontal region (%)").set_range(15, 35).run()
    known(at)
    button(at, "Start three readings").click().run()
    triplet(at)
    second = at.session_state[ui.STATE].check
    assert second.scale == check.scale and second.marks[0] == check.marks[0]
    assert second.marks[1].box == (15, 25, 35, 75)
    assert manual_store.cases(engine.root) == ()
    button(at, "Restart check").click().run()
    assert not at.exception and at.session_state[ui.STATE].check is None
    assert field(at.number_input, "Horizontal span (px)").value is None
    assert "Save manual case" not in labels(at)


def test_guard_changes_and_reading_token_are_not_replayed(source_app):
    at, engine = source_app
    mode(at.run())
    calibrate(at)
    field(at.text_input, "Known length (mm)").set_value("0.0001").run()
    assert at.warning and "Start three readings" not in labels(at)
    known(at)
    field(at.slider, "Horizontal region (%)").set_range(22, 23).run()
    assert button(at, "Start three readings").disabled
    known(at)
    button(at, "Start three readings").click().run()
    assert any("wider crop" in w.value for w in at.warning)
    field(at.slider, "Horizontal region (%)").set_range(25, 75).run()
    known(at)
    field(at.number_input, "Horizontal span (px)").set_value(99).run()
    assert not verification(at).value and "Start three readings" not in labels(at)
    verification(at).check().run()
    known(at)
    button(at, "Start three readings").click().run()
    point(at, 20, 20)
    old = at.session_state[annotation_ui.DRAFT]
    switch(at, "el")
    assert at.session_state[annotation_ui.DRAFT] == old
    switch(at, "en")
    point(at, 30, 30)
    button(at, "Record reading").click().run()
    assert "Record reading" not in labels(at)
    assert at.session_state[annotation_ui.DRAFT][0] != old[0]
    at.run()
    assert len(at.session_state[ui.STATE].check.current.samples) == 1
    field(at.number_input, "Light angle above the plate (°)").set_value(40).run()
    assert not at.exception and at.session_state[ui.STATE].check is None
    assert annotation_ui.DRAFT not in at.session_state
    assert field(at.number_input, "Horizontal span (px)").value is None
    assert manual_store.cases(engine.root) == ()


def test_explicit_permission_quality_and_mode_resets(source_app):
    at, engine = source_app
    begin(at.run())
    at.checkbox("manual_ack").uncheck().run()
    assert ui.STATE not in at.session_state and annotation_ui.DRAFT not in at.session_state
    assert "Record reading" not in labels(at)
    at.checkbox("manual_ack").check().run()
    assert at.session_state[ui.STATE].check is None
    field(at.number_input, "Min brightness").set_value(220.0).run()
    assert ui.STATE not in at.session_state and at.warning
    assert not any(w.label == "Horizontal span (px)" for w in at.number_input)
    field(at.number_input, "Min brightness").set_value(0.0).run()
    calibrate(at)
    known(at)
    button(at, "Start three readings").click().run()
    point(at, 12, 16)
    at.toggle("manual_entry_check_mode").set_value(False).run()
    assert ui.STATE not in at.session_state and annotation_ui.DRAFT not in at.session_state
    assert not at.exception and field(at.selectbox, "Manual outcome").value is None
    at.toggle("manual_entry_check_mode").set_value(True).run()
    assert at.session_state[ui.STATE].check is None
    upload(at, frame())
    assert ui.STATE not in at.session_state and not at.toggle("manual_entry_check_mode").value
    assert manual_store.cases(engine.root) == ()


def test_no_mixing_with_golden_reference(source_app):
    at, _ = source_app
    enter(at.run())
    pin(at)
    at.toggle("manual_entry_check_mode").set_value(True).run()
    assert not at.exception and ui.STATE not in at.session_state
    assert any("Remove the golden reference" in w.value for w in at.warning)
    button(at, "Remove golden reference").click().run()
    assert not at.exception and ui.STATE in at.session_state
    button(at, "Clear manual inspection").click().run()
    assert ui.STATE not in at.session_state and at.file_uploader[0].value is None
    assert at.checkbox("manual_ack").disabled and not at.checkbox("manual_ack").value
    at.file_uploader[0].set_value(("repeat.png", frame(), "image/png")).run()
    assert not at.checkbox("manual_ack").disabled and not at.checkbox("manual_ack").value
    assert ui.STATE not in at.session_state


def test_crop_cannot_cross_mode_boundary_and_first_mark_is_cancellable(source_app):
    at, _ = source_app
    enter(at.run())
    field(at.slider, "Horizontal region (%)").set_range(14, 32).run()
    at.toggle("manual_entry_check_mode").set_value(True).run()
    assert tuple(field(at.slider, "Horizontal region (%)").value) == (25, 75)
    calibrate(at)
    known(at)
    button(at, "Start three readings").click().run()
    point(at, 11, 17)
    button(at, "Discard current mark").click().run()
    assert not at.exception and annotation_ui.DRAFT not in at.session_state
    state = at.session_state[ui.STATE]
    assert state.choosing and state.check.scale == SCALE and state.check.current is None
    assert "Return to results" not in labels(at)
    field(at.slider, "Vertical region (%)").set_range(36, 48).run()
    at.session_state["manual_entry_initial"] = (18, 36, 55, 48)
    at.toggle("manual_entry_check_mode").set_value(False).run()
    assert not at.exception and "manual_entry_initial" not in at.session_state
    for axis in ["Horizontal", "Vertical"]:
        assert tuple(field(at.slider, axis + " region (%)").value) == (25, 75)


@pytest.mark.parametrize("role", ["operator", "supervisor"])
def test_check_download_and_sign_out(source_app, station, role):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), role, password)
    begin(at)
    triplet(at)
    assert any(w.label == "Download measurement check JSON" for w in at.get("download_button")) == (
        role == "supervisor"
    )
    button(at, "Sign out of station").click().run()
    assert labels(at) == {"Sign in"} and ui.STATE not in at.session_state
    assert not at.get("download_button")
