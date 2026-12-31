"""Synthetic-only matte plate profiles, human observations and station recovery."""

import json
import secrets
import sqlite3
from contextlib import closing
from dataclasses import replace
from io import BytesIO

import pytest
from PIL import Image
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_blind_review import assign, participants, save
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_inspection_backup import create
from test_inspection_backup import paths as paths
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_manual_inspection import add, frame
from test_manual_inspection_ui import consent, manual_mode
from test_review_app import button
from test_traceability import ITEM

from factoryvision.app.metal_surface_ui import _display
from factoryvision.inference import blind_review as blind
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal

BASE = metal.Setup("Upload", 900, 600)
SCRATCH = store.Observation("Scratch", "Undetermined")
CLEAR = store.Observation(store.CLEAR, "None")
UNKNOWN = store.Observation(store.UNCERTAIN, "Undetermined")


def test_roi_photometry_and_inclusive_limits():
    image = Image.new("RGB", (4, 2), "black")
    image.paste("white", (3, 0, 4, 2))
    setup = metal.Setup("Camera", 4, 2, (50, 0, 100, 100), 45, 127.5, 160, 1, 50)
    assert metal.load(setup.encode()) == setup
    assert b"image" not in setup.encode()
    reading = metal.measure(image, setup)
    assert reading.light == 127.5 and reading.bright == 50 and not reading.flags
    assert reading.edge == pytest.approx(255 / 2**0.5)
    assert metal.measure(
        image, replace(setup, min_edge=200, max_bright=49, min_light=128)
    ).flags == (metal.LOW, metal.SOFT, metal.GLARE)
    assert metal.measure(image, replace(setup, min_light=None, max_light=127)).flags == (
        metal.HIGH,
    )
    assert metal.measure(image, replace(setup, roi=(0, 0, 50, 100))).flags == (
        metal.FLAT,
        metal.LOW,
        metal.SOFT,
    )
    with pytest.raises(ValueError):
        metal.measure(image, BASE)


def test_precision_hints_for_rounded_readings():
    assert _display(127.4999, low=127.5) == "&lt;127.50"
    assert _display(127.5001, high=127.5) == "&gt;127.50"
    assert _display(0.00001) == "&gt;0.00"
    assert _display(127.5, low=127.5) == "127.50"


@pytest.mark.parametrize(
    "change",
    [
        dict(width=True),
        dict(height=0),
        dict(angle=91),
        dict(angle=False),
        dict(source="file"),
        dict(roi=[1, 2, 3]),
        dict(roi=[0, 0, 101, 50]),
        dict(roi=[20, 10, 20, 90]),
        dict(roi=[False, 0, 80, 40]),
        dict(max_bright=101),
        dict(min_light=0, max_light=0),
        dict(min_edge=float("nan")),
        dict(min_light=127.501),
        dict(min_light="5"),
        dict(filename="abc"),
        dict(format="unknown"),
        dict(width=4096, height=4096),
    ],
)
def test_bad_setup(change):
    with pytest.raises(ValueError, match="Invalid station"):
        metal.load(json.dumps(json.loads(BASE.encode()) | change).encode())


@pytest.mark.parametrize(
    "payload",
    [
        b"{}",
        b"[1]",
        b"\xff",
        b"x" * 2049,
        b"[" * 1400,
        b'{"format":"v1","format":"v1"}',
    ],
)
def test_malformed_setup(payload):
    with pytest.raises(ValueError, match="Invalid station"):
        metal.load(payload)


def test_refuse_inconsistent_assessment(tmp_path):
    suspect = metal.Assessment(BASE, metal.SUSPECT)
    for assessment, obs in (
        (suspect, CLEAR),
        (suspect, UNKNOWN),
        (replace(suspect, outcome=metal.NEGATIVE), SCRATCH),
        (replace(suspect, outcome="pass"), SCRATCH),
        (replace(suspect, flags=(metal.GLARE,)), SCRATCH),
        (replace(suspect, setup=replace(BASE, min_light=200)), SCRATCH),
        (replace(suspect, setup=replace(BASE, roi=(0, 0, 50, 40))), SCRATCH),
        (replace(suspect, setup=replace(BASE, source="Camera")), SCRATCH),
        (replace(suspect, setup=replace(BASE, height=500)), SCRATCH),
        (replace(suspect, outcome=metal.UNABLE, flags=(metal.LOW,)), UNKNOWN),
    ):
        with pytest.raises(store.ManualError):
            add(tmp_path, product="MetalParts", surface=assessment, observation=obs)
    with pytest.raises(store.ManualError):
        add(tmp_path, surface=suspect, observation=SCRATCH)
    assert not store.cases(tmp_path)


def test_mixed_legacy_cases_and_cascade(tmp_path):
    old = add(tmp_path)
    setup = replace(BASE, min_light=201)
    surface = metal.Assessment(setup, metal.UNABLE, (metal.LOW,))
    add(tmp_path, product="MetalParts", surface=surface, observation=SCRATCH)
    new, previous = store.cases(tmp_path)
    assert previous.key == old and previous.surface is None and new.surface == surface
    assert store.load_crop(tmp_path, new.key, new.version).width <= 256
    store.remove(tmp_path, new.key, new.version, confirmed=True)
    assert store.cases(tmp_path) == (previous,)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert db.execute("SELECT COUNT(*) FROM fv_surface").fetchone() == (0,)


def test_malformed_surface_record_cannot_be_displayed(tmp_path):
    add(
        tmp_path,
        product="MetalParts",
        surface=metal.Assessment(BASE, metal.NEGATIVE),
        observation=CLEAR,
    )
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        db.execute("UPDATE fv_surface SET flags=1")
        db.commit()
    with pytest.raises(store.ManualError):
        store.cases(tmp_path)


def test_surface_recovery_and_required_review(tmp_path, station, paths):
    users, _ = station
    path, dest, key = paths
    detail = metal.Assessment(BASE, metal.SUSPECT)
    with access.bind(tmp_path, users["operator"]):
        with pytest.raises(store.ManualError):
            add(tmp_path, product="MetalParts", surface=detail, observation=SCRATCH)
        add(
            tmp_path, product="MetalParts", surface=detail, observation=SCRATCH, request_review=True
        )
    with access.bind(tmp_path, users["supervisor"]):
        (case,) = store.cases(tmp_path)
        store.second_review(tmp_path, case.key, case.version, CLEAR, confirmed=True)
        (case,) = store.cases(tmp_path)
        assert case.surface == detail and case.first == SCRATCH and case.second == CLEAR
    report = create(tmp_path, users, path, key)
    new = secrets.token_urlsafe(27)
    backup.restore(dest, path, key, report.fingerprint, new, confirmed=True)
    admin = access.login(dest, "shift-admin", new)
    access.provision(dest, admin, "drill-reader", "reader", new)
    with access.bind(dest, access.login(dest, "drill-reader", new)):
        assert store.cases(dest) == (case,)


def field(widgets, label):
    return next(w for w in widgets if w.label == label)


def enter(at):
    manual_mode(at)
    at.selectbox("manual_group").set_value("MetalParts").run()
    at.selectbox("fv_plate_mode").set_value(metal.PROFILE).run()
    upload(at, frame())


def upload(at, data):
    at.file_uploader[0].set_value(("plate.png", data, "image/png")).run()
    assert not at.exception
    at.checkbox("manual_ack").check().run()
    assert not at.exception


def identify(at):
    field(at.checkbox, "I verified the part and its orientation.").check().run()


def visible(at):
    identify(at)
    field(at.checkbox, "The entire area is in focus and visible without glare.").check().run()


def outcome(at, value):
    field(at.selectbox, "Manual outcome").set_value(value).run()
    assert not at.exception


def test_surface_case_and_language(source_app):
    at, engine = source_app
    enter(at.run())
    assert field(at.selectbox, "Manual outcome").options == [metal.UNABLE]
    visible(at)
    outcome(at, metal.SUSPECT)
    consent(at).check().run()
    switch(at, "el")
    assert field(at.selectbox, "Αποτέλεσμα χειροκίνητου ελέγχου").value == metal.SUSPECT
    switch(at, "en")
    assert consent(at).value
    field(at.number_input, "Min brightness").set_value(10.0).run()
    assert field(at.selectbox, "Manual outcome").value is None
    visible(at)
    outcome(at, metal.SUSPECT)
    assert not consent(at).value
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    assert not at.exception
    (saved,) = store.cases(engine.root)
    assert saved.surface == metal.Assessment(replace(BASE, min_light=10), metal.SUSPECT)
    button(at, "Open case in Reports").click().run()
    assert not at.exception and any(w.value == metal.SUSPECT for w in at.markdown)


def test_pinned_setup_and_other_defect(source_app):
    at, engine = source_app
    enter(at.run())
    field(at.slider, "Inspection area X (%)").set_range(10, 95).run()
    button(at, "Pin setup for next part").click().run()
    assert at.session_state["fv_plate_setup"].roi == (10, 0, 95, 100)
    visible(at)
    outcome(at, metal.NEGATIVE)
    field(at.selectbox, "Check for other defects").set_value("Dent").run()
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    assert not at.exception
    (case,) = store.cases(engine.root)
    assert case.surface.outcome == metal.NEGATIVE and case.first.defect == "Dent"
    button(at, "Next manual inspection").click().run()
    upload(at, frame())
    assert field(at.slider, "Inspection area X (%)").value == (10, 95)
    assert not field(at.checkbox, "I verified the part and its orientation.").value
    data = BytesIO()
    Image.new("RGB", (24, 24), "white").save(data, "PNG")
    upload(at, data.getvalue())
    assert at.error and not any(s.label == "Manual outcome" for s in at.selectbox)
    button(at, "Forget pinned setup").click().run()
    assert not at.error and field(at.selectbox, "Manual outcome").options == [metal.UNABLE]


def test_import_and_unable(source_app):
    at, engine = source_app
    enter(at.run())
    load = at.file_uploader("manual_entry_plate_load")
    load.set_value(("settings.json", b"{}", "application/json")).run()
    assert at.error and not at.exception
    setup = replace(BASE, angle=45, max_bright=20, min_light=180)
    at.file_uploader(load.key).set_value(
        ("settings.json", setup.encode(), "application/json")
    ).run()
    assert not at.exception and not at.error
    assert field(at.number_input, "Light angle above the plate (°)").value == 45
    assert field(at.selectbox, "Manual outcome").options == [metal.UNABLE]
    identify(at)
    outcome(at, metal.UNABLE)
    field(at.checkbox, "A possible scratch is visible in the selected crop.").check().run()
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    (case,) = store.cases(engine.root)
    assert (
        case.surface == metal.Assessment(setup, metal.UNABLE, (metal.LOW,))
        and case.first == SCRATCH
    )


def test_protected_surface_operator(source_app, station):
    at, engine = source_app
    _, password = station
    sign_in(at.run(), "operator", password)
    enter(at)
    assert not any(b.label == "Save setup JSON" for b in at.get("download_button"))
    identify(at)
    outcome(at, metal.UNABLE)
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    assert not at.exception
    button(at, "Open case in Reports").click().run()
    assert not at.exception
    assert any("Awaiting second review" in w.value for w in at.markdown)


def test_blind_offer_on_traced_station_without_cause(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["operator"]):
        add(
            tmp_path,
            product="MetalParts",
            surface=metal.Assessment(BASE, metal.NEGATIVE),
            observation=CLEAR,
            production=replace(ITEM, serial="DIFFERENT"),
        )
    assign(tmp_path, users)
    reviewer, _ = participants(tmp_path, station)
    with access.bind(tmp_path, reviewer):
        task = blind.offer(tmp_path)
        assert task is not None
        save(tmp_path, task)


def test_explicit_fake_camera_resume(source_app):
    at, _ = source_app
    manual_mode(at.run())
    at.selectbox("manual_group").set_value("MetalParts").run()
    at.selectbox("fv_plate_mode").set_value(metal.PROFILE).run()
    at.radio("inspect_source").set_value("Camera").run()
    jpg = BytesIO()
    with Image.open(BytesIO(frame())) as sample:
        sample.save(jpg, "JPEG")
    still = ("synthetic.jpg", jpg.getvalue(), "image/jpeg")
    at.camera_input[0].set_value(still).run()
    at.checkbox("manual_ack").check().run()
    field(at.number_input, "Light angle above the plate (°)").set_value(42).run()
    button(at, "Pin setup for next part").click().run()
    visible(at)
    outcome(at, metal.SUSPECT)
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    button(at, "Next manual inspection").click().run()
    assert not at.camera_input and at.radio("inspect_source").value == "Upload"
    at.radio("inspect_source").set_value("Camera").run()
    at.camera_input[0].set_value(still).run()
    assert not at.exception and not at.checkbox("manual_ack").value
    assert field(at.number_input, "Light angle above the plate (°)").value == 42
    button(at, "Clear manual inspection").click().run()
    assert "fv_plate_setup" not in at.session_state and not at.camera_input


def test_switch_resets_and_outside_crop_blocks(source_app):
    at, _ = source_app
    enter(at.run())
    field(at.slider, "Inspection area X (%)").set_range(0, 55).run()
    visible(at)
    outcome(at, metal.SUSPECT)
    assert any("inside the inspection area" in n.value for n in at.warning)
    assert not any(n.label == "Save manual case" for n in at.button)
    at.selectbox("fv_plate_mode").set_value("Standard manual").run()
    assert not at.exception and at.selectbox("manual_entry_defect").value is None
    at.selectbox("fv_plate_mode").set_value(metal.PROFILE).run()
    assert not at.exception and field(at.selectbox, "Manual outcome").value is None
    assert not field(at.checkbox, "I verified the part and its orientation.").value
