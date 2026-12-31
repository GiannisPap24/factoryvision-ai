"""Interactive manual paths use the retained crop, independently of any comparison."""

import secrets
import sqlite3
from contextlib import closing
from dataclasses import replace
from io import BytesIO

import pytest
from PIL import Image
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import labels, sign_in
from test_inspection_backup import create
from test_inspection_backup import paths as paths
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_manual_inspection import add, frame
from test_manual_inspection_ui import consent
from test_metal_surface import BASE, CLEAR, SCRATCH, UNKNOWN, enter, field, outcome, upload, visible
from test_review_app import button
from test_traceability import ITEM

from factoryvision.app import annotation_ui as ui
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal
from factoryvision.inference import surface_annotation as lines

LINE = lines.Annotation(((0, 0), (89, 42), (255, 170)))
SURFACE = metal.Assessment(BASE, metal.SUSPECT)


def annotated(root, **kwargs):
    defaults = dict(product="MetalParts", observation=SCRATCH, surface=SURFACE, annotation=LINE)
    return add(root, **(defaults | kwargs))


@pytest.mark.parametrize(
    "points",
    [
        (),
        ((0, 0),),
        ((0, 0), (0, 0)),
        ((0, 0), (5, 6), (0, 0)),
        ((True, 4), (5, 3)),
        ((0.0, 4), (4, 3)),
        ((1, 2), (256, 2)),
        ((1, 2), (2, 171)),
        ((1, 2), (-1, 2)),
        ((0, 1, 2), (0, 1)),
        ("x", "y"),
        [(0, 0), (1, 1)],
        tuple((i, i) for i in range(33)),
    ],
)
def test_invalid_coordinates_never_create(tmp_path, points):
    with pytest.raises(store.ManualError):
        annotated(tmp_path, annotation=lines.Annotation(points))
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "changes",
    [
        {"confirmed": False},
        {"permitted": False},
        {"surface": None},
        {"annotation": object()},
        {"annotation": replace(LINE, verdict=lines.VERDICTS[0])},
        {"observation": CLEAR, "surface": metal.Assessment(BASE, metal.NEGATIVE)},
        {"observation": UNKNOWN, "surface": metal.Assessment(BASE, metal.UNABLE)},
        {
            "observation": store.Observation("Dent", "Undetermined"),
            "surface": metal.Assessment(replace(BASE, roi=(30, 0, 100, 100)), metal.NEGATIVE),
        },
    ],
)
def test_invalid_context_never_creates_store(tmp_path, changes):
    with pytest.raises(store.ManualError):
        annotated(tmp_path, **changes)
    assert not list(tmp_path.iterdir())


def test_prior_case_crop_and_cascade(tmp_path):
    old = add(tmp_path)
    annotated(tmp_path, annotation=None)
    annotated(tmp_path, production=ITEM)
    saved, plain, prior = store.cases(tmp_path)
    assert prior.key == old and prior.annotation is plain.annotation is None
    assert saved.annotation == LINE and saved.production is not None
    original = store.load_crop(tmp_path, saved.key, saved.version)
    with Image.open(BytesIO(frame())) as source:
        assert original.tobytes() == store.region(source, saved.box).tobytes()
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2011,)
        assert db.execute("SELECT points FROM fv_annotations").fetchone() == (
            bytes([0, 0, 89, 42, 255, 170]),
        )
    store.remove(tmp_path, saved.key, saved.version, confirmed=True)
    assert store.cases(tmp_path) == (plain, prior)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert db.execute("SELECT COUNT(*) FROM fv_annotations").fetchone() == (0,)


def test_lifetime_and_stale_review(tmp_path, monkeypatch):
    annotated(tmp_path, surface=metal.Assessment(BASE, metal.UNABLE))
    (case,) = store.cases(tmp_path)
    assert case.status == "Recorded" and case.surface.outcome == metal.UNABLE
    monkeypatch.setattr(store, "_now", lambda: case.saved + store.PHOTO - 1)
    assert store.cases(tmp_path) == (case,)
    monkeypatch.setattr(store, "_now", lambda: case.saved + store.PHOTO)
    with pytest.raises(store.ManualError):
        store.load_crop(tmp_path, case.key, case.version)
    (expired,) = store.cases(tmp_path)
    assert not expired.has_crop and expired.annotation is None and expired.version != case.version
    assert expired.surface == case.surface and expired.first == case.first
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert db.execute("SELECT COUNT(*) FROM fv_annotations").fetchone() == (0,)
    monkeypatch.setattr(store, "_now", lambda: case.saved + store.ORDINARY)
    assert not store.cases(tmp_path)


@pytest.mark.parametrize("column", ["points=x'01010101'", "points=x'0000ffff'", "verdict='fake'"])
def test_invalid_line_cannot_be_read(tmp_path, column):
    annotated(tmp_path)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db, db:
        db.execute("UPDATE fv_annotations SET " + column)
    with pytest.raises(store.ManualError):
        store.cases(tmp_path)


def test_protected_review_and_recovery(tmp_path, station, paths):
    users, _ = station
    path, dest, key = paths
    with access.bind(tmp_path, users["operator"]):
        with pytest.raises(store.ManualError):
            annotated(tmp_path)
        annotated(tmp_path, request_review=True, production=ITEM)
        (saved,) = store.cases(tmp_path)
        assert saved.status == store.PENDING
    review = (tmp_path, saved.key, saved.version, CLEAR)
    with access.bind(tmp_path, users["reader"]), pytest.raises(access.Denied):
        store.second_review(*review, confirmed=True, location=lines.VERDICTS[0])
    with access.bind(tmp_path, users["supervisor"]):
        for bad in (None, "approve", True):
            with pytest.raises(store.ManualError):
                store.second_review(*review, confirmed=True, location=bad)
        assert store.cases(tmp_path) == (saved,)
        store.second_review(*review, confirmed=True, location=lines.VERDICTS[1])
        with pytest.raises(store.ManualError):
            store.second_review(*review, confirmed=True, location=lines.VERDICTS[0])
        (case,) = store.cases(tmp_path)
        assert case.annotation == replace(LINE, verdict=lines.VERDICTS[1])
        assert case.first == SCRATCH and case.second == CLEAR and case.version != saved.version
    report = create(tmp_path, users, path, key)
    new = secrets.token_urlsafe(27)
    backup.restore(dest, path, key, report.fingerprint, new, confirmed=True)
    admin = access.login(dest, "shift-admin", new)
    access.provision(dest, admin, "drill-reader", "reader", new)
    with access.bind(dest, access.login(dest, "drill-reader", new)):
        assert store.cases(dest) == (case,)
        assert store.load_crop(dest, case.key, case.version).size == saved.crop_size


def test_event_validation_and_replay():
    from streamlit.util import AttributeDictionary

    size = (50, 40)
    event = {"revision": "current", "extra": [[0, 0], [45, 37]]}
    path = ui._append(event, "current", (), size)
    assert ui._append(AttributeDictionary(edit=event).edit, "current", (), size) == path
    assert path == ((0, 0), (45, 37))
    assert ui._append(event, "next", path, size) == path
    for bad in (
        None,
        {},
        event | {"extra": [[1, 1]], "image": "bad"},
        event | {"extra": []},
        event | {"extra": [[0, 40]]},
        event | {"extra": [[4, True]]},
        event | {"extra": [[1]]},
    ):
        with pytest.raises(ValueError):
            ui._append(bad, "current", (), size)
    with pytest.raises(ValueError):
        ui._append(event, "current", path, size)


def start(at):
    enter(at)
    visible(at)
    outcome(at, metal.SUSPECT)
    field(at.toggle, "Annotate finding").set_value(True).run()
    assert not at.exception and "Save manual case" not in labels(at)


def point(at, x, y, action="Add point"):
    field(at.number_input, "Point X (px)").set_value(x)
    field(at.number_input, "Point Y (px)").set_value(y)
    button(at, action).click().run()
    assert not at.exception


def test_numeric_editor_consent_and_reports(source_app):
    at, engine = source_app
    start(at.run())
    point(at, 0, 0)
    assert "Save manual case" not in labels(at)
    assert any(w.value.endswith("· 1 point") for w in at.caption)
    point(at, 89, 42)
    consent(at).check().run()
    point(at, 255, 170)
    assert not consent(at).value
    switch(at, "el")
    assert at.session_state[ui.DRAFT][2] == LINE.points
    assert button(at, "Προσθήκη σημείου")
    switch(at, "en")
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    assert not at.exception and ui.DRAFT not in at.session_state
    (saved,) = store.cases(engine.root)
    assert saved.annotation == LINE
    button(at, "Open case in Reports").click().run()
    assert not at.exception and field(at.toggle, "Show marked crop").value
    assert any("1. X 0 · Y 0\n2. X 89 · Y 42\n3. X 255 · Y 170" in w.value for w in at.markdown)
    field(at.toggle, "Show marked crop").set_value(False).run()
    assert not at.exception and store.cases(engine.root) == (saved,)


def test_edit_undo_and_context_reset(source_app):
    at, _ = source_app
    start(at.run())
    point(at, 4, 5)
    point(at, 6, 7)
    point(at, 4, 5)
    assert any("Line unchanged" in w.value for w in at.warning)
    point(at, 10, 20, "Replace last point")
    assert at.session_state[ui.DRAFT][2] == ((4, 5), (10, 20))
    button(at, "Undo last point").click().run()
    assert "Save manual case" not in labels(at)
    button(at, "Clear line").click().run()
    assert at.session_state[ui.DRAFT][2] == ()
    point(at, 2, 3)
    point(at, 5, 8)
    consent(at).check().run()
    field(at.slider, "Horizontal region (%)").set_range(20, 65).run()
    assert ui.DRAFT not in at.session_state and "Save manual case" not in labels(at)
    visible(at)
    outcome(at, metal.SUSPECT)
    assert not field(at.toggle, "Annotate finding").value
    assert not consent(at).value
    field(at.toggle, "Annotate finding").set_value(True).run()
    point(at, 2, 3)
    upload(at, frame())
    assert ui.DRAFT not in at.session_state


def test_too_narrow_for_interactive_line_keeps_case_available(source_app):
    at, _ = source_app
    enter(at.run())
    field(at.slider, "Horizontal region (%)").set_range(22, 23).run()
    visible(at)
    outcome(at, metal.SUSPECT)
    assert any("Widen the narrow side" in w.value for w in at.caption)
    assert not any(w.label == "Annotate finding" for w in at.toggle)
    assert button(at, "Save manual case").disabled


def test_location_review_requires_own_verdict(source_app, station):
    at, engine = source_app
    users, password = station
    sign_in(at.run(), "operator", password)
    start(at)
    point(at, 2, 3)
    point(at, 14, 8)
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    button(at, "Sign out of station").click().run()
    sign_in(at, "supervisor", password)
    button(at, "Reports").click().run()
    at.toggle("manual_open").set_value(True).run()
    field(at.toggle, "Review this region").set_value(True).run()
    field(at.selectbox, "Defect type").set_value("Scratch").run()
    field(at.selectbox, "Severity").set_value("Minor").run()
    assert "Save second review" not in labels(at)
    field(at.selectbox, "Line location").set_value(lines.VERDICTS[0]).run()
    confirm = "I reviewed this crop and confirm my observation."
    field(at.checkbox, confirm).check().run()
    field(at.selectbox, "Line location").set_value(lines.VERDICTS[2]).run()
    assert not field(at.checkbox, confirm).value
    field(at.checkbox, confirm).check().run()
    button(at, "Save second review").click().run()
    assert not at.exception and any(w.value == lines.VERDICTS[2] for w in at.markdown)
    with access.bind(engine.root, users["reader"]):
        (case,) = store.cases(engine.root)
        assert case.annotation.verdict == lines.VERDICTS[2]
