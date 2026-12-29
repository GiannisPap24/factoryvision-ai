"""Synthetic inspection inputs and generated station credentials in temporary stores."""

import sqlite3
from contextlib import closing

import pytest
from test_app import app as app
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_app import run_button
from test_history_ui import enable, upload
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_launch_readiness import source_app as source_app
from test_manual_inspection import add, frame
from test_manual_inspection_ui import consent, manual_mode
from test_manual_inspection_ui import upload as manual_upload
from test_review_app import button, save
from test_traceability import ITEM, LABEL, LOT, OTHER, matches
from test_visual_memory_ui import prepare, store_case
from test_workbench_ui import fabricated_inspection_app as fabricated_inspection_app

from factoryvision.inference import inspection_history, manual_store, visual_store
from factoryvision.inference import traceability as trace


def labels(at):
    assert not at.exception
    return {b.label for b in at.button}


def start(at, scope, method="Manual"):
    key = "production_" + scope + "_"
    at.toggle(key + "enabled").set_value(True).run()
    if method != "Manual":
        at.selectbox(key + "method").set_value(method).run()
    assert not at.exception
    return key + method + "_"


def confirm(at):
    return next(c for c in at.checkbox if c.label.startswith("I checked these codes"))


def fill(at, prefix, *, barcode=False):
    for name in ("product", "lot", "line", "shift", "station"):
        at.text_input(prefix + name).set_value(getattr(ITEM, name))
    at.text_input(prefix + "Image 001_serial").set_value(ITEM.serial)
    at.text_input(prefix + "Image 001_view").set_value(ITEM.view)
    at.run()
    if barcode:
        assert any(t.label == "Barcode serial" for t in at.text_input)
    assert not at.exception and not confirm(at).value


def test_manual_consent_bound_to_codes_and_replacement(source_app):
    at, engine = source_app
    manual_mode(at.run())
    manual_upload(at)
    consent(at).check().run()
    prefix = start(at, "manual")
    assert "Save manual case" not in labels(at)
    fill(at, prefix)
    confirm(at).check().run()
    assert button(at, "Save manual case").disabled
    consent(at).check().run()
    at.text_input(prefix + "lot").set_value("ANOTHER").run()
    assert "Save manual case" not in labels(at) and not confirm(at).value
    confirm(at).check().run()
    assert not consent(at).value
    at.file_uploader[0].set_value(("changed.png", frame(), "image/png")).run()
    assert not at.checkbox("manual_ack").value
    assert not at.toggle("production_manual_enabled").value
    assert not manual_store.cases(engine.root)


@pytest.mark.parametrize("method", ["Manual", "QR", "Barcode"])
def test_manual_identity_and_report_jump(source_app, method):
    at, engine = source_app
    manual_mode(at.run())
    manual_upload(at)
    prefix = start(at, "manual", method)
    if method == "QR":
        field = prefix + "Image 001_label"
        at.text_input(field).set_value("unrecognized:input").run()
        assert "Save manual case" not in labels(at)
        at.text_input(field).set_value(LABEL).run()
    else:
        fill(at, prefix, barcode=method == "Barcode")
    confirm(at).check().run()
    consent(at).check().run()
    button(at, "Save manual case").click().run()
    assert not at.exception and not at.text_input
    (row,) = matches(engine.root)
    assert row.production.trace.method == method and row.production.trace.item == ITEM.item
    button(at, "Reports").click().run()
    at.toggle("production_open").set_value(True).run()
    at.text_input("production_search_serial").set_value("bad-query!").run()
    assert "Find records" not in labels(at)
    at.text_input("production_search_serial").set_value("00012").run()
    button(at, "Find records").click().run()
    assert any(row.reference == c.value for c in at.code)
    assert any("Serial 00012" in x.value and "LOT-007" in x.value for x in at.text)
    button(at, "Show in Manual cases").click().run()
    assert not at.exception and at.selectbox("manual_selection").value == row.reference
    at.text_input("production_search_serial").set_value("12").run()
    assert "Show in Manual cases" not in labels(at)
    button(at, "Find records").click().run()
    assert any("No retained records" in i.value for i in at.info)


@pytest.mark.parametrize("category", ["Cashew", "MetalParts (experimental)"])
@pytest.mark.parametrize("page", ["Inspect", "Compare", "Batch"])
def test_trace_survives_review_and_history_once_per_input(
    fabricated_inspection_app, tmp_path, category, page
):
    at, calls = fabricated_inspection_app
    at.selectbox[0].set_value(category).run()
    enable(at)
    upload(at, page)
    batch = page == "Batch"
    scope = "batch" if batch else "single"
    key = start(at, scope, "QR")
    assert run_button(at).disabled
    at.text_input(key + "Image 001_label").set_value(LABEL).run()
    if batch:
        assert run_button(at).disabled
        assert at.text_input(key + "Image 002_label").label == "QR label · Image 002"
        at.text_input(key + "Image 002_label").set_value(LABEL.replace("FRONT", "BACK")).run()
        assert any("2 views · 1 distinct item." in x.value for x in at.info)
    confirm(at).check().run()
    assert not run_button(at).disabled
    run_button(at).click().run()
    assert not at.exception
    ran = len(calls)
    rows = matches(tmp_path)
    assert len(rows) == (2 if batch else 1)
    if not batch:
        at.text_input(key + "Image 001_label").set_value(LABEL.replace("00012", "00999")).run()
        assert run_button(at).disabled
    index = int(page != "Inspect")
    if index:
        next(s for s in at.selectbox if s.label == "Result to review").set_value(index).run()
    bundle = save(at, scope, index=index)
    expected = OTHER.view if batch else ITEM.view
    assert bundle.production[bundle.records[index].evidence.image_id].view == expected
    prepare(at)
    store_case(at)
    (visual,) = [r for r in matches(tmp_path) if r.source == "Visual case"]
    with closing(sqlite3.connect(tmp_path / visual_store.FILE)) as db:
        assert db.execute("SELECT image FROM fv_trace").fetchone() == (
            bundle.records[index].evidence.image_id,
        )
    assert visual.production.trace.serial == "00012" and visual.production.trace.view == expected
    button(at, "Reports").click().run()
    assert not at.exception and len(calls) == ran and inspection_history.browse(tmp_path).count == 1
    assert any("LOT-007" in t.value for t in at.text)


def test_batch_mixed_lots_and_rejected_inputs_do_not_shift_ids(fabricated_inspection_app, tmp_path):
    at, calls = fabricated_inspection_app
    enable(at)
    button(at, "Batch").click().run()
    good = ("generated.png", frame(), "image/png")
    at.file_uploader[0].set_value([good, ("bad.png", b"bad", "image/png"), good]).run()
    at.checkbox("batch_ack").check().run()
    prefix = start(at, "batch", "Barcode")
    at.checkbox(prefix + "shared").uncheck().run()
    for name in ("line", "shift", "station"):
        at.text_input(prefix + name).set_value(getattr(ITEM, name))
    for image, lot in [("Image 001", "A"), ("Image 003", "B")]:
        for name in ("serial", "lot", "product", "view"):
            assert at.text_input(prefix + image + "_" + name).label.endswith(" · " + image)
        for name, value in [("serial", "007"), ("lot", lot), ("product", "X")]:
            at.text_input(prefix + image + "_" + name).set_value(value)
    at.run()
    confirm(at).check().run()
    run_button(at).click().run()
    assert not at.exception and len(calls) == 2
    rows = matches(tmp_path, trace.Query(serial="007"))
    assert {r.image: r.production.trace.lot for r in rows} == {"Image 001": "A", "Image 003": "B"}


def test_session_trace_without_saving_and_clear(fabricated_inspection_app, tmp_path):
    at, calls = fabricated_inspection_app
    upload(at, "Inspect")
    key = start(at, "single", "Barcode")
    at.checkbox(key + "full").check().run()
    at.text_input(key + "Image 001_label").set_value(LABEL).run()
    confirm(at).check().run()
    run_button(at).click().run()
    assert not at.exception and len(calls) == 1 and not matches(tmp_path)
    assert at.session_state["fv_review_single_bundle"].production["Image 001"].method == "Barcode"
    button(at, "Clear image and results").click().run()
    assert not at.exception and not any(
        k.startswith("production_single_") for k in at.session_state.to_dict()
    )
    assert not matches(tmp_path) and "fv_review_single_bundle" not in at.session_state


def test_reader_sees_search_only_and_signout_clears(source_app, station):
    from factoryvision.inference import inspection_access as access

    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        add(engine.root, production=ITEM)
    sign_in(at.run(), "reader", password)
    at.toggle("production_open").set_value(True).run()
    at.text_input("production_search_lot").set_value(LOT.lot).run()
    button(at, "Find records").click().run()
    assert "Show in Manual cases" in labels(at)
    button(at, "Show in Manual cases").click().run()
    assert "Delete manual case" not in labels(at) and "Inspect" not in labels(at)
    assert any("shift-operator" in t.value for t in at.caption)
    button(at, "Sign out of station").click().run()
    assert "LOT-007" not in repr(at.session_state.to_dict())
    sign_in(at, "admin", password)
    assert not any(t.label == "Open product search" for t in at.toggle)


def test_single_accepted_batch_input_still_identified(fabricated_inspection_app, tmp_path):
    at, calls = fabricated_inspection_app
    enable(at)
    button(at, "Batch").click().run()
    at.file_uploader[0].set_value(
        [("bad.png", b"bad", "image/png"), ("ok.png", frame(), "image/png")]
    ).run()
    at.checkbox("batch_ack").check().run()
    prefix = start(at, "batch", "QR")
    assert any("**Image 002**" in entry.value for entry in at.markdown)
    at.text_input(prefix + "Image 002_label").set_value(LABEL).run()
    assert any("Link to Image 002" in entry.value for entry in at.caption)
    confirm(at).check().run()
    run_button(at).click().run()
    (row,) = matches(tmp_path)
    assert not at.exception and row.image == "Image 002" and len(calls) == 1
