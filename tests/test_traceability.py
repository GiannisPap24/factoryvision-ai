"""Synthetic production codes only. No scanner, model, image dataset or real station."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from uuid import uuid4

import pytest
from test_follow_up import OPEN, change
from test_inspection_access import station as station
from test_manual_inspection import add
from test_reporting import snapshot
from test_visual_store import START, visual
from test_visual_store import clock as clock

from factoryvision.inference import history_export, inspection_vault, trace_lookup
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference import manual_store as manual
from factoryvision.inference import traceability as trace
from factoryvision.inference import visual_store as store

LABEL = "FV1|gear.2|LOT-007|00012|LINE_3|AM|Q1|FRONT"
ITEM = trace.Trace("gear.2", "LOT-007", "00012", "LINE_3", "AM", "Q1", "FRONT")
OTHER = replace(ITEM, view="BACK", shift="PM", station="Q2")
LOT = trace.Query(lot=ITEM.lot)


def matches(root, query=LOT):
    rows, limited = trace_lookup.find(root, query)
    assert not limited
    return rows


@pytest.mark.parametrize(
    "value",
    [
        "",
        None,
        True,
        12,
        ".",
        "-X",
        "=4+3",
        "+5",
        "@A",
        "../etc",
        "X/Y",
        "X\\Y",
        "X\n",
        "X\t",
        "X Y",
        "A" * 33,
        "Α12",
        "X\x00",
        "X|Y",
        "<b>",
    ],
)
def test_strict_code_boundaries(value):
    with pytest.raises(trace.InvalidTrace):
        replace(ITEM, lot=value)
    with pytest.raises(trace.InvalidTrace):
        trace.Query(serial=value)
    with pytest.raises(trace.InvalidTrace):
        trace.scan(value, "Barcode", context=("X", "Q", "L", "M", "S", "A"))


def test_decoded_labels_and_barcode_serial_keep_case_and_leading_zeroes():
    for method in ("QR", "Barcode"):
        assert trace.scan(LABEL, method) == replace(ITEM, method=method)
    assert trace.scan(
        "00012", "Barcode", context=("gear.2", "LOT-007", "LINE_3", "AM", "Q1", "FRONT")
    ) == replace(ITEM, method="Barcode")
    assert trace.code("0" * 32) == "0" * 32
    assert OTHER.item == ITEM.item
    for raw, method in (
        (LABEL, "Text"),
        (LABEL + "|X", "QR"),
        (LABEL.replace("FV1", "FV2"), "QR"),
        (LABEL.replace("AM", ""), "Barcode"),
        ("00012", "QR"),
        (None, "QR"),
        ("Z" * 235, "QR"),
        (LABEL + "\r", "QR"),
        ("https://invalid.example", "QR"),
    ):
        with pytest.raises(trace.InvalidTrace):
            trace.scan(raw, method)
    with pytest.raises(trace.InvalidTrace):
        replace(ITEM, method="Auto")


def test_no_save_on_browse_or_malformed_assignment(tmp_path):
    assert not matches(tmp_path)
    run = history.from_batch(snapshot())
    for bad in [True, {}, {"Image 001": object()}, {"Image 002": ITEM}]:
        with pytest.raises(history.HistoryError):
            history.append(tmp_path, run, production=bad)
    with pytest.raises(manual.ManualError):
        add(tmp_path, production=LABEL)
    with pytest.raises(store.StorageError):
        store.save(tmp_path, visual(), permitted=True, production={"lot": "bad"})
    assert not list(tmp_path.iterdir())


def test_history_per_input_repeat_views_and_export_isolation(tmp_path):
    original = history.from_batch(snapshot())
    m = original.measurements[0]
    run = replace(original, measurements=(m, replace(m, image_id="Image 003")), rejected=1)
    links = {"Image 001": ITEM, "Image 003": OTHER}
    with pytest.raises(history.HistoryError):
        history.append(tmp_path, run, production={**links, "Image 002": ITEM})
    history.append(tmp_path, run, production=links)
    history.append(tmp_path, run, production=links)
    for conflict in [None, {"Image 001": OTHER, "Image 003": ITEM}]:
        with pytest.raises(history.HistoryError):
            history.append(tmp_path, run, production=conflict)
    assert history.browse(tmp_path).runs == (run,)
    events = matches(tmp_path)
    assert len(events) == 2 and {r.image: r.production.trace for r in events} == links
    assert all(r.reference == run.run_id and r.reference != ITEM.lot for r in events)
    assert not matches(tmp_path, trace.Query(lot="lot-007"))
    assert not matches(tmp_path, trace.Query(serial="12"))
    files = history_export.build(tmp_path, history.browse(tmp_path))
    assert b"LOT-007" not in files.csv_bytes + files.json_bytes
    assert len(history.production_links(tmp_path, run)) == 2
    history.remove(tmp_path, snapshot=history.browse(tmp_path).snapshot, run_id=run.run_id)
    assert not matches(tmp_path) and not history.production_links(tmp_path, run)
    with closing(sqlite3.connect(tmp_path / history.FILE)) as db:
        assert db.execute("SELECT COUNT(*) FROM fv_trace").fetchone() == (0,)


def test_compare_is_one_input_and_legacy_rows_survive_upgrade(tmp_path):
    run = history.from_batch(snapshot())
    history.append(tmp_path, run)
    assert not history.production_links(tmp_path, run)
    other = history.from_batch(snapshot("cashew", "spatial_mean"))
    compare = replace(other, workflow="Compare", measurements=run.measurements + other.measurements)
    history.append(tmp_path, compare, production={trace.SINGLE: ITEM})
    (row,) = matches(tmp_path)
    assert row.source == "Compare" and row.reference == compare.run_id
    assert len(history.browse(tmp_path).runs) == 2
    assert not history.production_links(tmp_path, run)
    with pytest.raises(history.HistoryError):
        history.append(tmp_path, run, production={trace.SINGLE: ITEM})
    history.remove(tmp_path, snapshot=history.browse(tmp_path).snapshot, run_id=None)
    assert not matches(tmp_path)


def test_product_lot_serial_identity_manual_expiry_and_legacy_rows(tmp_path, monkeypatch):
    stamp = START
    monkeypatch.setattr(manual, "_now", lambda: stamp)
    old = add(tmp_path)
    key = add(tmp_path, production=ITEM)
    add(tmp_path, production=OTHER)
    add(tmp_path, production=replace(ITEM, lot="OTHER"))
    add(tmp_path, production=replace(ITEM, product="OTHER"))
    assert next(c for c in manual.cases(tmp_path) if c.key == old).production is None
    assert len(matches(tmp_path)) == 3
    assert len(matches(tmp_path, trace.Query(serial="00012"))) == 4
    query = trace.Query(*ITEM.item)
    rows = matches(tmp_path, query)
    assert len(rows) == 2 and {r.production.trace.view for r in rows} == {"FRONT", "BACK"}
    assert all(r.production.operator is None for r in rows)
    stamp += manual.PHOTO
    case = next(c for c in manual.cases(tmp_path) if c.key == key)
    assert case.production.trace == ITEM and not case.has_crop
    manual.remove(tmp_path, key, case.version, confirmed=True)
    assert len(matches(tmp_path, query)) == 1
    stamp = START + manual.ORDINARY
    assert not matches(tmp_path, query)
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db:
        assert db.execute("SELECT COUNT(*) FROM fv_trace").fetchone() == (0,)


@pytest.mark.parametrize("legacy_follow_up", [True, False])
def test_traced_visual_follow_up_both_upgrade_orders_and_retention(
    tmp_path, clock, legacy_follow_up
):
    if legacy_follow_up:
        old = store.save(tmp_path, visual(), permitted=True)
        change(tmp_path, old, OPEN)
    value = visual()
    key = store.save(tmp_path, value, permitted=True, production=ITEM)
    assert change(tmp_path, key, OPEN).production.trace == ITEM
    current = store.inventory(tmp_path)
    assert current.schema_version == 12
    assert store.load(tmp_path, current.token, key).info == value.info
    store.pin(tmp_path, current.token, key, confirmed=True)
    clock(90)
    (row,) = matches(tmp_path)
    assert row.reference == key and row.source == "Visual case"
    clock(180)
    assert not matches(tmp_path)


def test_cross_store_search_and_bounded_latest(tmp_path, monkeypatch):
    run = history.from_batch(snapshot())
    history.append(tmp_path, run, production={trace.SINGLE: ITEM})
    visual_id = store.save(tmp_path, visual(), permitted=True, production=OTHER)
    case = add(tmp_path, production=ITEM)
    rows = matches(tmp_path)
    assert {r.reference for r in rows} == {run.run_id, visual_id, case}
    assert [r.saved for r in rows] == sorted((r.saved for r in rows), reverse=True)
    monkeypatch.setattr(trace_lookup, "PAGE", 2)
    assert trace_lookup.find(tmp_path, LOT) == (rows[:2], True)
    store.remove(tmp_path, store.inventory(tmp_path).token, visual_id, confirmed=True)
    assert len(matches(tmp_path)) == 2


def test_protected_actor_and_role_rules_and_restore(tmp_path, station):
    users, password = station
    run = history.from_batch(snapshot())
    with access.bind(tmp_path, users["operator"]):
        history.append(tmp_path, run, production={trace.SINGLE: ITEM})
        key = add(tmp_path, request_review=True, production=OTHER)
        store.save(tmp_path, visual(), permitted=True, production=ITEM)
    with access.bind(tmp_path, users["reader"]):
        assert len(matches(tmp_path)) == 3
        with pytest.raises(access.Denied):
            add(tmp_path, production=ITEM)
        with pytest.raises(access.Denied):
            history.append(
                tmp_path, replace(run, run_id=uuid4().hex), production={trace.SINGLE: OTHER}
            )
    with access.bind(tmp_path, users["administrator"]), pytest.raises(access.Denied):
        matches(tmp_path)
    with access.bind(tmp_path, users["supervisor"]):
        (case,) = manual.cases(tmp_path)
        manual.second_review(tmp_path, key, case.version, case.first, confirmed=True)
        rows = matches(tmp_path)
        assert all(r.production.operator == "shift-operator" for r in rows)
        assert next(r for r in rows if r.reference == key).production.trace == OTHER
    for user in users.values():
        access.logout(user)
    path = tmp_path / inspection_vault.FILE
    blob = path.read_bytes()
    assert b"LOT-007" not in blob and b"gear.2" not in blob and b"fv_trace" not in blob
    path.unlink()
    with pytest.raises(access.Denied):
        matches(tmp_path)
    path.write_bytes(blob)
    reader = access.login(tmp_path, "shift-reader", password)
    with access.bind(tmp_path, reader):
        assert matches(tmp_path) == rows


def test_damaged_trace_rows_and_unexpected_schema_fail_closed(tmp_path):
    add(tmp_path, production=ITEM)
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db, db:
        db.execute("UPDATE fv_trace SET lot='not a code'")
    with pytest.raises(manual.ManualError):
        matches(tmp_path)
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db, db:
        db.execute("DROP TABLE fv_trace")
    with pytest.raises(manual.ManualError):
        manual.cases(tmp_path)


def test_visual_wrong_input_id_does_not_open(tmp_path):
    store.save(tmp_path, visual(), permitted=True, production=ITEM)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db, db:
        db.execute("UPDATE fv_trace SET image='Image 003'")
    with pytest.raises(store.StorageError):
        matches(tmp_path)
