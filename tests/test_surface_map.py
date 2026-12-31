"""Synthetic multi-finding maps, two storage modes and the operator workflow."""

import json
import secrets
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import labels, sign_in
from test_inspection_backup import create
from test_inspection_backup import paths as paths
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_manual_inspection import frame
from test_manual_inspection_ui import consent
from test_metal_surface import SCRATCH, field
from test_review_app import button
from test_surface_annotation import SURFACE, annotated, point, start
from test_surface_measurement import GRADE, MARK, SCALE, rate, spans
from test_traceability import ITEM

from factoryvision.app import surface_map_ui as ui
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal
from factoryvision.inference import surface_map as maps
from factoryvision.inference import surface_measurement as met
from factoryvision.inference.surface_annotation import VERDICTS, Annotation
from factoryvision.inference.uploads import decode_upload

BOX = (25, 25, 75, 75)
FAR = (80, 10, 95, 30)
MINOR = met.Grade("Minor", met.BASES[1], True)
EXTRA = maps.Finding("Scratch", BOX, Annotation(((10, 3), (120, 16)), scale=SCALE, grade=MINOR))
DENT = maps.Finding("Dent", FAR, Annotation(((12, 7), (30, 14)), scale=SCALE))


def mapped(root, **overrides):
    args = dict(
        annotation=MARK, additional=(EXTRA, DENT), map_confirmed=True, map_scale_verified=True
    )
    return annotated(root, **(args | overrides))


def test_mixed_legacy_same_region_and_other_regions(tmp_path):
    annotated(tmp_path, annotation=MARK)
    (old,) = store.cases(tmp_path)
    mapped(tmp_path, additional=(EXTRA,))
    shared, prior = store.cases(tmp_path)
    assert prior == old and old.findings == (maps.Finding("Scratch", BOX, MARK),)
    assert list(store.load_map(tmp_path, shared.key, shared.version)) == [BOX]
    with pytest.raises(store.ManualError):
        store.load_map(tmp_path, old.key, old.version)
    third = replace(DENT, line=replace(DENT.line, points=((4, 2), (22, 18))))
    fourth = replace(DENT, box=(0, 5, 18, 16))
    mapped(tmp_path, additional=(EXTRA, DENT, third, fourth), production=ITEM)
    case, *rest = store.cases(tmp_path)
    assert rest == [shared, old] and case.production
    assert case.findings == (old.findings[0], EXTRA, DENT, third, fourth)
    assert case.first == SCRATCH and case.status == "Recorded"
    images = store.load_map(tmp_path, case.key, case.version)
    assert list(images) == [BOX, FAR, fourth.box]
    original = decode_upload(frame())
    assert images[BOX].tobytes() == store.region(original, BOX).tobytes()
    assert images[FAR].size == (128, 114)
    assert images[FAR].tobytes() == maps.crop(original, FAR).tobytes()
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (4011,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT COUNT(*) FROM fv_surface_maps").fetchone() == (2,)
        assert db.execute("SELECT COUNT(crop) FROM fv_surface_maps").fetchone() == (1,)
    store.remove(tmp_path, case.key, case.version, confirmed=True)
    assert store.cases(tmp_path) == (shared, old)


def test_pixel_only_first_save_and_deadlines(tmp_path, monkeypatch):
    line = Annotation(((100, 32), (164, 45)))
    extra = replace(DENT, line=Annotation(((5, 5), (21, 26))))
    mapped(tmp_path, annotation=line, additional=(extra,))
    (case,) = store.cases(tmp_path)
    assert case.additional == (extra,)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (4001,)
        assert not db.execute("SELECT * FROM fv_line_details").fetchall()
    monkeypatch.setattr(store, "_now", lambda: case.saved + store.PHOTO - 1)
    assert store.load_map(tmp_path, case.key, case.version)
    monkeypatch.setattr(store, "_now", lambda: case.saved + store.PHOTO)
    with pytest.raises(store.ManualError):
        store.load_map(tmp_path, case.key, case.version)
    (expired,) = store.cases(tmp_path)
    assert not expired.findings and not expired.has_crop and expired.first == SCRATCH
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        for table in ("fv_annotations", "fv_line_details", "fv_surface_maps"):
            assert not db.execute(f"SELECT * FROM {table}").fetchall()
    monkeypatch.setattr(store, "_now", lambda: case.saved + store.ORDINARY)
    assert not store.cases(tmp_path)


@pytest.mark.parametrize(
    "changes",
    [
        dict(map_confirmed=False),
        dict(map_confirmed=1),
        dict(map_scale_verified=False),
        dict(map_scale_verified=1),
        dict(
            annotation=Annotation(((10, 10), (30, 10))),
            additional=(replace(EXTRA, line=Annotation(((30, 10), (20, 10), (10, 10)))),),
        ),
        dict(annotation=None),
        dict(additional=[EXTRA]),
        dict(additional=(EXTRA,) * 5),
        dict(additional=(EXTRA, EXTRA)),
        dict(additional=(None,)),
        dict(additional=(replace(EXTRA, line=replace(MARK, points=MARK.points[::-1])),)),
        dict(additional=(replace(EXTRA, defect="No visible defect"),)),
        dict(additional=(replace(EXTRA, defect="free text"),)),
        dict(additional=(replace(DENT, box=(0, 0, 75, 75)),)),
        dict(additional=(replace(DENT, box=(0, 0, 5, 75)),)),
        dict(additional=(replace(DENT, box=(0, 1, 80, 40)),)),
        dict(additional=(replace(DENT, box=(10, 20, 10, 40)),)),
        dict(additional=(replace(EXTRA, line=replace(EXTRA.line, scale=None)),)),
        dict(additional=(replace(EXTRA, line=replace(EXTRA.line, verdict=VERDICTS[0])),)),
        dict(additional=(replace(EXTRA, line=replace(EXTRA.line, points=((1, 2), (256, 3)))),)),
        dict(
            additional=(
                replace(EXTRA, line=replace(EXTRA.line, grade=replace(MINOR, confirmed=False))),
            )
        ),
        dict(surface=replace(SURFACE, setup=replace(SURFACE.setup, roi=(10, 10, 80, 90)))),
        dict(
            surface=replace(SURFACE, outcome=metal.NEGATIVE),
            observation=store.Observation("Dent", "Minor"),
        ),
    ],
)
def test_bad_maps_never_reach_storage(tmp_path, changes):
    with pytest.raises(store.ManualError):
        mapped(tmp_path, **changes)
    assert not (tmp_path / store.FILE).exists()


def test_unresolved_keeps_only_pixel_scratches(tmp_path):
    args = dict(
        surface=replace(SURFACE, outcome=metal.UNABLE),
        annotation=replace(MARK, scale=None, grade=None),
    )
    for f in (DENT, EXTRA):
        with pytest.raises(store.ManualError):
            mapped(tmp_path, **args, additional=(replace(f, line=replace(f.line, scale=None)),))
    extra = replace(EXTRA, line=replace(EXTRA.line, scale=None, grade=None))
    mapped(tmp_path, **args, additional=(extra,))
    assert store.cases(tmp_path)[0].additional == (extra,)


@pytest.mark.parametrize(
    "damage",
    ["empty", "bad-data", "short", "free-text", "orphan", "crop", "bad-grade", "extra", "unknown"],
)
def test_damage_refused(tmp_path, damage):
    mapped(tmp_path)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db, db:
        entries = json.loads(db.execute("SELECT items FROM fv_surface_maps").fetchone()[0])
        if damage == "orphan":
            db.execute("UPDATE fv_surface_maps SET parent='foreign'")
        elif damage == "crop":
            db.execute("UPDATE fv_surface_maps SET crop=x'01'")
        else:
            if damage == "free-text":
                entries[0][0] = "other text"
            if damage == "short":
                entries[1][2] = [[12, 21]]
            if damage == "bad-grade":
                entries[0][3] = [None, None]
            if damage == "extra":
                entries[0].append("unexpected")
            if damage == "unknown":
                entries[0][4] = VERDICTS[0]
            raw = {"empty": b"[]", "bad-data": b"{"}.get(
                damage, json.dumps(entries, separators=(",", ":")).encode()
            )
            db.execute("UPDATE fv_surface_maps SET items=?", (raw,))
    with pytest.raises(store.ManualError):
        store.cases(tmp_path)


def test_supervised_map_backup_restore_expiry(tmp_path, station, paths, monkeypatch):
    users, _ = station
    path, dest, key = paths
    with access.bind(tmp_path, users["operator"]):
        mapped(tmp_path, request_review=True, production=ITEM)
        (case,) = store.cases(tmp_path)
        assert case.status == store.PENDING
        before = store.load_map(tmp_path, case.key, case.version)
    args = (tmp_path, case.key, case.version, store.Observation("Scratch", "Major"))
    with access.bind(tmp_path, users["operator"]), pytest.raises(access.Denied):
        store.second_review(*args, confirmed=True, location=VERDICTS)
    with access.bind(tmp_path, users["supervisor"]):
        for bad in (None, VERDICTS[0], VERDICTS[:2], ("bad", *VERDICTS[1:]), (*VERDICTS[:2], None)):
            with pytest.raises(store.ManualError):
                store.second_review(*args, confirmed=True, location=bad)
            assert store.cases(tmp_path) == (case,)
        store.second_review(*args, confirmed=True, location=VERDICTS)
        (reviewed,) = store.cases(tmp_path)
        assert tuple(f.line.verdict for f in reviewed.findings) == VERDICTS
        assert reviewed.first == SCRATCH and reviewed.additional[0].line.grade == MINOR
        with pytest.raises(store.ManualError):
            store.load_map(tmp_path, case.key, case.version)
    report = create(tmp_path, users, path, key)
    assert report.inventory.crops == 2 and report.inventory.manual_cases == 1
    password = secrets.token_urlsafe(27)
    backup.restore(dest, path, key, report.fingerprint, password, confirmed=True)
    admin = access.login(dest, "shift-admin", password)
    access.provision(dest, admin, "drill-reader", "reader", password)
    with access.bind(dest, access.login(dest, "drill-reader", password)):
        assert store.cases(dest) == (reviewed,)
        images = store.load_map(dest, case.key, reviewed.version)
        assert {box: im.tobytes() for box, im in images.items()} == {
            box: im.tobytes() for box, im in before.items()
        }
    with access.bind(tmp_path, users["supervisor"]):
        mapped(tmp_path, request_review=True)
        other = store.cases(tmp_path)[0]
        store.remove(tmp_path, other.key, other.version, confirmed=True)
        assert store.cases(tmp_path) == (reviewed,)
        monkeypatch.setattr(store, "_now", lambda: reviewed.saved + store.PHOTO)
        (after,) = store.cases(tmp_path)
        assert not after.findings and not after.has_crop and after.second == reviewed.second
        assert store.cases(tmp_path) == (after,)


def test_badges_clear_adjacent_lines():
    paths = [[(393, 301), (562, 301)], [(376, 331), (444, 382)]]
    a, b = ui._labels(paths)
    assert a != b and (b[0] < 365 or abs(b[1] - 301) >= 28)
    clustered = ui._labels([[(24, 24), (24, 30)]] * 5)
    assert len(set(clustered)) == 5 and all(24 <= x <= 936 and 24 <= y <= 576 for x, y in clustered)


def test_geometry_and_blank_areas(tmp_path):
    mapped(tmp_path)
    (case,) = store.cases(tmp_path)
    images = store.load_map(tmp_path, case.key, case.version)
    original = decode_upload(frame())
    before = original.tobytes()
    snap = {b: i.tobytes() for b, i in images.items()}
    for selected in (0, 1, 2):
        full = ui.render(case.surface.setup, case.findings, images, selected, original)
        limited = ui.render(case.surface.setup, case.findings, images, selected)
        assert full.getpixel((104, 96)) == (33, 33, 33)
        assert limited.getpixel((104, 96)) == (12, 28, 41)
        assert full.size == limited.size == (960, 600)
    assert original.tobytes() == before
    assert {b: i.tobytes() for b, i in images.items()} == snap
    assert maps.project((1, 2), (100, 40, 500, 130), (100, 30)) == (106, 47.5)
    assert maps._corners([(0, 2), (1, 2), (2, 2), (1, 2), (2, 3)]) == [
        (0, 2),
        (2, 2),
        (1, 2),
        (2, 3),
    ]


def last(items, label):
    return [w for w in items if w.label.startswith(label)][-1]


def more(at, a=(5, 10), b=(56, 25)):
    for x, y in (a, b):
        last(at.number_input, "Point X").set_value(x)
        last(at.number_input, "Point Y").set_value(y)
        last(at.button, "Add point").click().run()
        assert not at.exception


def begin(at):
    start(at)
    point(at, 10, 20)
    point(at, 55, 33)


def test_draft_replacement_duplicate_cancellation_and_reset(source_app):
    at, engine = source_app
    begin(at.run())
    consent(at).check().run()
    button(at, "Add another finding").click().run()
    assert "Save manual case" not in labels(at)
    more(at, (55, 33), (10, 20))
    assert any(w.value == maps.DUPLICATE for w in at.warning)
    assert "Add to map" not in labels(at)
    last(at.button, "Clear line").click().run()
    more(at)
    button(at, "Add to map").click().run()
    assert not at.exception and not consent(at).value
    field(at.selectbox, "Focus finding").set_value(1).run()
    button(at, "Redraw finding 2").click().run()
    more(at)
    button(at, "Cancel edit").click().run()
    assert len(at.session_state[ui.STATE].extras) == 1
    field(at.selectbox, "Focus finding").set_value(1).run()
    button(at, "Redraw finding 2").click().run()
    more(at, (45, 22), (55, 23))
    button(at, "Replace finding").click().run()
    assert at.session_state[ui.STATE].extras[0].line.points == ((45, 22), (55, 23))
    field(at.selectbox, "Focus finding").set_value(1).run()
    button(at, "Remove finding 2").click().run()
    assert not at.session_state[ui.STATE].extras
    assert "all listed crops" not in consent(at).label
    button(at, "Add another finding").click().run()
    more(at)
    button(at, "Add to map").click().run()
    rate(at)
    assert len(at.session_state[ui.STATE].extras) == 1
    field(at.slider, "Horizontal region (%)").set_range(18, 65).run()
    assert ui.STATE not in at.session_state and ui.DRAFT not in at.session_state
    assert not store.cases(engine.root)


def test_separate_crop_verified_scale_grade_and_reports(source_app):
    at, engine = source_app
    begin(at.run())
    spans(at)
    rate(at)
    button(at, "Add another finding").click().run()
    field(at.selectbox, "Additional finding type").set_value("Dent").run()
    field(at.toggle, "Use another region").set_value(True).run()
    field(at.slider, "Additional region X (%)").set_range(80, 95)
    field(at.slider, "Additional region Y (%)").set_range(10, 30).run()
    more(at)
    assert "Add to map" not in labels(at)
    last(at.checkbox, "I verified that both").check().run()
    last(at.toggle, "Record a provisional severity").set_value(True).run()
    last(at.selectbox, "Assessment basis").set_value(MINOR.basis)
    last(at.selectbox, "Provisional line severity").set_value(MINOR.level).run()
    last(at.checkbox, "I am authorized").check().run()
    button(at, "Add to map").click().run()
    assert not at.exception and "Save manual case" not in labels(at)
    last(at.checkbox, "I verified both physical").check().run()
    assert not consent(at).value and button(at, "Save manual case").disabled
    field(at.selectbox, "Focus finding").set_value(1).run()
    assert any("Finding 2 · Crop 128" in c.value for c in at.caption)
    switch(at, "el")
    assert field(at.selectbox, "Επιλογή ευρήματος").value == 1
    assert any("Προσωρινή σοβαρότητα" in c.value for c in at.markdown)
    switch(at, "en")
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    assert (
        not at.exception and ui.STATE not in at.session_state and ui.DRAFT not in at.session_state
    )
    (saved,) = store.cases(engine.root)
    (finding,) = saved.additional
    assert saved.annotation.grade == GRADE and saved.annotation.scale == SCALE
    assert finding == maps.Finding(
        "Dent", FAR, Annotation(((5, 10), (56, 25)), scale=SCALE, grade=MINOR)
    )
    button(at, "Open case in Reports").click().run()
    field(at.selectbox, "Focus finding").set_value(1).run()
    assert not at.exception and any("Saved regions only" in w.value for w in at.caption)
    assert any("Provisional line severity · Minor" in w.value for w in at.markdown)
    assert any("Finding 2 · Crop 128" in w.value for w in at.caption)
    switch(at, "el")
    assert any(w.value == "Χάρτης επιφάνειας" for w in at.subheader)
    assert not at.exception


def test_supervisor_reviews_every_location(source_app, station):
    at, engine = source_app
    users, password = station
    sign_in(at.run(), "operator", password)
    begin(at)
    button(at, "Add another finding").click().run()
    more(at)
    button(at, "Add to map").click().run()
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    button(at, "Sign out of station").click().run()
    sign_in(at, "supervisor", password)
    button(at, "Reports").click().run()
    at.toggle("manual_open").set_value(True).run()
    field(at.toggle, "Review this region").set_value(True).run()
    field(at.selectbox, "Defect type").set_value("Scratch").run()
    field(at.selectbox, "Severity").set_value("Minor").run()
    last(at.selectbox, "Location of finding 1").set_value(VERDICTS[0]).run()
    assert "Save second review" not in labels(at)
    last(at.selectbox, "Location of finding 2").set_value(VERDICTS[1]).run()
    last(at.checkbox, "I reviewed all mapped").check().run()
    last(at.selectbox, "Location of finding 2").set_value(VERDICTS[2]).run()
    assert not last(at.checkbox, "I reviewed all mapped").value
    last(at.checkbox, "I reviewed all mapped").check().run()
    button(at, "Save second review").click().run()
    assert not at.exception
    with access.bind(engine.root, users["reader"]):
        (case,) = store.cases(engine.root)
        assert [f.line.verdict for f in case.findings] == [VERDICTS[0], VERDICTS[2]]
