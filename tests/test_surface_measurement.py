"""Synthetic-only source geometry, manual declarations, consent and recovery."""

import math
import secrets
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import labels
from test_inspection_backup import create
from test_inspection_backup import paths as paths
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_manual_inspection_ui import consent
from test_metal_surface import SCRATCH, enter, field, outcome, visible
from test_review_app import button
from test_surface_annotation import LINE, SURFACE, annotated, point, start
from test_traceability import ITEM

from factoryvision.app import measurement_ui as ui
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal
from factoryvision.inference import surface_measurement as met
from factoryvision.inference.surface_annotation import VERDICTS, Annotation

SCALE = met.Scale(100, 10000, 100, 20000, verified=True)
GRADE = met.Grade("Major", met.BASES[0], confirmed=True)
MARK = replace(LINE, scale=SCALE, grade=GRADE)


def test_corner_is_not_a_chord_and_roi_is_not_crop():
    surface = replace(SURFACE, setup=replace(SURFACE.setup, roi=(10, 20, 90, 80)))
    points = ((10, 20), (40, 20), (40, 60))
    line = Annotation(points, scale=SCALE)

    def read(mark):
        return met.measure(mark, (100, 100), (210, 170, 310, 270), surface)

    result = read(line)
    assert result.pixels == pytest.approx((70, 50, 53.1301023542))
    assert result.millimetres == pytest.approx(
        (11, math.hypot(3, 8), math.degrees(math.atan2(8, 3)))
    )
    assert result.start == (220, 190) and result.end == (250, 230)
    assert result.position == pytest.approx((160.5 / 720 * 100, 75.5 / 360 * 100))
    assert not result.edge
    reverse = read(replace(line, points=points[::-1]))
    assert reverse.position == pytest.approx(result.position)
    assert reverse.pixels == pytest.approx(result.pixels)
    assert reverse.millimetres == pytest.approx(result.millimetres)
    assert read(replace(line, scale=None)).millimetres is None
    assert read(replace(line, scale=None)).pixels == result.pixels


def test_horizontal_chord_is_exact_after_fractional_thumbnail_mapping():
    surface = metal.Assessment(metal.Setup("Upload", 1656, 294), metal.SUSPECT)
    points = ((20, 14), (47, 0), (99, 1), (182, 14))
    for path in (points, points[::-1]):
        mark = Annotation(path, scale=SCALE)
        metrics = met.measure(mark, (256, 54), (546, 15, 1209, 156), surface)
        assert metrics.pixels.angle == metrics.millimetres.angle == 0
        assert metrics.pixels.chord == 162 * 663 / 256


def test_thumbnail_rounding_frame_offsets_and_pixel_centres():
    dims = met.measure(LINE, (256, 171), (225, 150, 675, 450), SURFACE)
    sx, sy = 450 / 256, 300 / 171
    assert dims.edge and dims.millimetres is None
    assert dims.start == pytest.approx((224.5 + sx / 2, 149.5 + sy / 2))
    assert dims.end == pytest.approx((674.5 - sx / 2, 449.5 - sy / 2))
    assert dims.pixels.length == pytest.approx(
        math.hypot(89 * sx, 42 * sy) + math.hypot(166 * sx, 128 * sy)
    )
    assert dims.pixels.chord == pytest.approx(math.hypot(255 * sx, 170 * sy))
    with pytest.raises(ValueError):
        met.measure(LINE, (256, 171), (0, 0, 255, 170), SURFACE)


@pytest.mark.parametrize(
    "end,angle", [((10, 20), 0), ((20, 30), 90), ((20, 10), 90), ((30, 10), 135), ((10, 10), 45)]
)
def test_undirected_clockwise_axis(end, angle):
    result = met.measure(Annotation(((20, 20), end)), (64, 64), (10, 20, 74, 84), SURFACE)
    assert result.pixels.angle == pytest.approx(angle)
    assert result.pixels.chord == result.pixels.length


@pytest.mark.parametrize(
    "mm",
    [
        0,
        True,
        None,
        "-1",
        "0.0001",
        "1.1234",
        "1000001",
        "inf",
        "NaN",
        "1,23.5",
        "0,000",
        "1e3",
        "1 000",
        "1.2\n",
    ],
)
def test_distances_must_be_finite_positive_and_exact(mm):
    with pytest.raises(ValueError):
        met.micrometres(mm)
    assert met.micrometres("0.001") == 1 and met.micrometres("34,567") == 34567
    assert met.micrometres("1.2") == met.micrometres("1,20") == 1200


@pytest.mark.parametrize(
    "change",
    [
        dict(scale=replace(SCALE, verified=False)),
        dict(scale=replace(SCALE, verified=1)),
        dict(scale=replace(SCALE, x_px=0)),
        dict(scale=replace(SCALE, y_px=600)),
        dict(scale=replace(SCALE, x_px=900)),
        dict(scale=replace(SCALE, y_um=0)),
        dict(scale=replace(SCALE, x_um=True)),
        dict(scale=replace(SCALE, x_um=1_000_000_001)),
        dict(scale=object()),
        dict(grade=object()),
        dict(grade=replace(GRADE, confirmed=False)),
        dict(grade=replace(GRADE, basis="length")),
        dict(grade=replace(GRADE, level="Reject")),
    ],
)
def test_unconfirmed_or_invalid_entries_never_create_a_case(tmp_path, change):
    with pytest.raises(store.ManualError):
        annotated(tmp_path, annotation=replace(MARK, **change))
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("line", [MARK, replace(MARK, scale=None), replace(MARK, grade=None)])
def test_assessable_only_preserve_legacy_cascade_and_expire(tmp_path, monkeypatch, line):
    with pytest.raises(store.ManualError):
        annotated(tmp_path, annotation=line, surface=replace(SURFACE, outcome=metal.UNABLE))
    annotated(tmp_path)
    (legacy,) = store.cases(tmp_path)
    annotated(tmp_path, annotation=line, production=ITEM)
    saved, prior = store.cases(tmp_path)
    assert legacy == prior and prior.annotation.scale is prior.annotation.grade is None
    assert saved.annotation == line and saved.first == SCRATCH
    assert saved.first.severity == "Undetermined" and saved.status == "Recorded"

    def count():
        with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
            assert db.execute("PRAGMA user_version").fetchone() == (3011,)
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            return db.execute("SELECT COUNT(*) FROM fv_line_details").fetchone()[0]

    assert count() == 1
    annotated(tmp_path, annotation=line)
    another = store.cases(tmp_path)[0]
    assert count() == 2
    store.remove(tmp_path, another.key, another.version, confirmed=True)
    assert count() == 1
    monkeypatch.setattr(store, "_now", lambda: saved.saved + store.PHOTO - 1)
    assert store.cases(tmp_path)[0] == saved
    monkeypatch.setattr(store, "_now", lambda: saved.saved + store.PHOTO)
    with pytest.raises(store.ManualError):
        store.load_crop(tmp_path, saved.key, saved.version)
    expired = store.cases(tmp_path)[0]
    assert count() == 0 and expired.annotation is None and not expired.has_crop
    assert expired.first == SCRATCH and expired.production == saved.production


@pytest.mark.parametrize("column", ["x_px=900", "y_um=0", "severity='Reject'", "basis='fake'"])
def test_corrupt_details_fail_closed(tmp_path, column):
    annotated(tmp_path, annotation=MARK)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db, db:
        db.execute("UPDATE fv_line_details SET " + column)
    with pytest.raises(store.ManualError):
        store.cases(tmp_path)


def test_protected_backup_preserves_review_disagreement(tmp_path, station, paths):
    users, _ = station
    path, dest, key = paths
    with access.bind(tmp_path, users["operator"]):
        annotated(tmp_path, annotation=MARK, request_review=True, production=ITEM)
        (saved,) = store.cases(tmp_path)
        assert saved.status == store.PENDING
    with access.bind(tmp_path, users["supervisor"]):
        store.second_review(
            tmp_path,
            saved.key,
            saved.version,
            store.Observation("Scratch", "Minor"),
            confirmed=True,
            location=VERDICTS[0],
        )
        (reviewed,) = store.cases(tmp_path)
        assert reviewed.first == SCRATCH and reviewed.annotation == replace(
            MARK, verdict=VERDICTS[0]
        )
        assert reviewed.second.severity == "Minor"
    report = create(tmp_path, users, path, key)
    new = secrets.token_urlsafe(27)
    backup.restore(dest, path, key, report.fingerprint, new, confirmed=True)
    admin = access.login(dest, "shift-admin", new)
    access.provision(dest, admin, "drill-reader", "reader", new)
    with access.bind(dest, access.login(dest, "drill-reader", new)):
        assert store.cases(dest) == (reviewed,)
        assert store.load_crop(dest, saved.key, reviewed.version).size == saved.crop_size


def verification(at):
    return next(w for w in at.checkbox if w.label.startswith("I verified a perpendicular"))


def authorize(at):
    return next(w for w in at.checkbox if w.label.startswith("I am authorized and applied"))


def spans(at):
    field(at.toggle, "Use physical calibration").set_value(True).run()
    assert "Save manual case" not in labels(at)
    for name, value in (
        ("Horizontal span (px)", 100),
        ("Horizontal distance (mm)", "10,0"),
        ("Vertical span (px)", 100),
        ("Vertical distance (mm)", "20.0"),
    ):
        field(at.text_input if isinstance(value, str) else at.number_input, name).set_value(value)
    at.run()
    assert not at.exception and "Save manual case" not in labels(at)
    verification(at).check().run()
    assert any("Operator-verified spans" in w.value for w in at.caption)


def rate(at):
    field(at.toggle, "Record a provisional severity").set_value(True).run()
    assert "Save manual case" not in labels(at)
    field(at.selectbox, "Assessment basis").set_value(GRADE.basis)
    field(at.selectbox, "Provisional line severity").set_value(GRADE.level).run()
    assert "Save manual case" not in labels(at)
    authorize(at).check().run()


def test_preview_and_reports_are_identical_and_bilingual(source_app):
    at, engine = source_app
    start(at.run())
    point(at, 0, 0)
    assert not any(w.value == "Trace measurements" for w in at.subheader)
    point(at, 89, 42)
    point(at, 255, 170)
    assert any("crop edge" in w.value for w in at.warning)
    assert any("Pixels only" in w.value for w in at.caption)
    assert not any("Estimated size" in w.value for w in at.markdown)
    spans(at)
    rate(at)
    consent(at).check().run()
    switch(at, "el")
    assert not at.exception
    assert any("Μετρήσεις γραμμής" in w.value for w in at.subheader)
    assert any("10,000 mm" in w.value and "20,000 mm" in w.value for w in at.caption)
    values = met.measure(MARK, (256, 171), (225, 150, 675, 450), SURFACE).millimetres
    assert sum('class="fv-trace-metrics"' in w.proto.body for w in at.get("html")) == 2
    expected = f"<dd>{values.length:.3f}</dd>".replace(".", ",")
    assert any(
        expected in w.proto.body and "Μήκος διαδρομής (mm)" in w.proto.body for w in at.get("html")
    )
    switch(at, "en")
    assert consent(at).value
    button(at, "Save manual case").click().run()
    assert not at.exception
    (saved,) = store.cases(engine.root)
    assert saved.annotation == MARK and saved.first == SCRATCH
    button(at, "Open case in Reports").click().run()
    assert not at.exception
    assert any("Operator-verified spans" in w.value for w in at.caption)
    assert any(
        "Provisional line severity · Major · Approved work instruction" in w.value
        for w in at.markdown
    )
    assert not any(w.label == "Use physical calibration" for w in at.toggle)


def test_changes_reset_confirmation_and_never_silently_save(source_app):
    at, engine = source_app
    start(at.run())
    point(at, 10, 10)
    point(at, 20, 20)
    spans(at)
    rate(at)
    consent(at).check().run()
    field(at.selectbox, "Provisional line severity").set_value("Minor").run()
    assert not authorize(at).value and "Save manual case" not in labels(at)
    authorize(at).check().run()
    assert not consent(at).value
    consent(at).check().run()
    field(at.text_input, "Horizontal distance (mm)").set_value("0.0").run()
    assert any("positive distances" in w.value for w in at.warning)
    assert "Save manual case" not in labels(at)
    field(at.text_input, "Horizontal distance (mm)").set_value("15").run()
    assert not verification(at).value
    verification(at).check().run()
    point(at, 25, 25)
    assert not verification(at).value and "Save manual case" not in labels(at)
    field(at.toggle, "Use physical calibration").set_value(False).run()
    if field(at.toggle, "Record a provisional severity").value:
        field(at.toggle, "Record a provisional severity").set_value(False).run()
    assert not at.exception and not consent(at).value and not store.cases(engine.root)


def test_unresolved_crop_remains_pixel_only(source_app):
    at, _ = source_app
    enter(at.run())
    visible(at)
    outcome(at, metal.UNABLE)
    field(at.checkbox, "A possible scratch is visible in the selected crop.").check().run()
    field(at.toggle, "Annotate finding").set_value(True).run()
    point(at, 5, 7)
    point(at, 31, 34)
    assert not at.exception and any("View unresolved" in w.value for w in at.info)
    assert not any(
        w.label in ("Use physical calibration", "Record a provisional severity") for w in at.toggle
    )
    assert button(at, "Save manual case").disabled


def test_tiny_values_do_not_appear_as_zero():
    assert ui._distance(0.000001) == "<0.001"


@pytest.mark.parametrize(
    "location,level,fragment",
    [
        (VERDICTS[0], "Major", "ratings agree"),
        (VERDICTS[0], "Minor", "ratings differ"),
        (VERDICTS[0], "Undetermined", "left severity undetermined"),
        (VERDICTS[1], "Major", "Do not compare"),
        (VERDICTS[2], "Minor", "Do not compare"),
    ],
)
def test_severity_comparison_needs_same_confirmed_location(
    source_app, station, location, level, fragment
):
    from test_inspection_access_ui import sign_in

    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        annotated(engine.root, annotation=MARK, request_review=True)
        (case,) = store.cases(engine.root)
    with access.bind(engine.root, users["supervisor"]):
        store.second_review(
            engine.root,
            case.key,
            case.version,
            store.Observation("Scratch", level),
            confirmed=True,
            location=location,
        )
    sign_in(at.run(), "supervisor", password)
    button(at, "Reports").click().run()
    at.toggle("manual_open").set_value(True).run()
    assert not at.exception
    assert any(fragment in w.value for w in (*at.caption, *at.warning))
    assert not any(w.label == "Record a provisional severity" for w in at.toggle)
