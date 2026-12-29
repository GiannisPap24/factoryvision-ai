"""Cross-lot comparisons use generated compact grids and synthetic product links only."""

from dataclasses import replace
from uuid import uuid4

import pytest
from test_inspection_access import station as station
from test_traceability import ITEM
from test_visual_store import clock as clock
from test_visual_store import visual

from factoryvision.inference import inspection_access as access
from factoryvision.inference import lot_recurrence as lot
from factoryvision.inference import visual_store as store

FULL = (0, 0, 100, 100)
LOTS = ("A", "B")


def record(
    root, name, part, points=((8, 10),), *, serial=None, setup=7, view="FRONT", source="Upload"
):
    saved = visual()
    grid = bytearray(4096)
    for x, y in points:
        grid[y * 64 + x] = 255
    info = saved.info
    evidence = replace(info.evidence, inspection_id="fvi1-" + uuid4().hex)
    info = replace(info, evidence=evidence, part=part, setup=setup, source=source)
    trace = replace(ITEM, lot=name, serial=serial or str(part), view=view) if name else None
    return store.save(
        root, replace(saved, info=info, grid=bytes(grid)), permitted=True, production=trace
    )


def series(root):
    return [
        record(root, name, n, ((5 + n, 6 + n),))
        for name, n in zip("AABB", range(1, 5), strict=True)
    ]


def details(root):
    view = lot.inventory(root)
    (selected,) = lot.options(view.entries)
    return view.token, selected


def test_registration_respects_position_scale_edges_and_all_tied_peak_cells(tmp_path, monkeypatch):
    first = record(tmp_path, "A", 1, ((10, 10), (11, 11)))
    second = record(tmp_path, "B", 2, ((42, 42),))
    more = [
        record(tmp_path, "B", n, peaks)
        for n, peaks in enumerate((((2, 2), (40, 62)), ((4, 4), (40, 44)), (), ((26, 29),)), 3)
    ]
    before = lot.inventory(tmp_path)
    token, setup = details(tmp_path)
    boxes = {k: FULL for k in (first, second, *more)}
    boxes[second] = (55, 55, 95, 95)
    boxes[more[0]] = (20, 20, 90, 100)
    monkeypatch.setattr(store, "load", lambda *a: pytest.fail("Unexpected crop read"))
    a, b = lot.compare(tmp_path, token, setup, LOTS, boxes, independent=True)
    assert a.counts[0] == b.counts[0] == 1
    assert a.items == a.usable == 1 and b.items == 5 and b.usable == 2
    assert b.counts[4] == 1 and sum(b.counts) == 2
    reasons = {r.key: r.reason for r in b.rows}
    assert [reasons[k] for k in more] == [lot.OUTSIDE, lot.TIE, lot.FLAT, lot.COUNTED]
    assert lot.inventory(tmp_path) == before


def test_one_view_per_item_no_substitution_and_identity_conflicts(tmp_path, clock):
    old = record(tmp_path, "A", 1, ())
    clock(0, 20)
    later = record(tmp_path, "A", 1)
    other = record(tmp_path, "B", 2)
    duplicate = record(tmp_path, "B", 3, serial="2")
    reused = record(tmp_path, "A", 4)
    record(tmp_path, "C", 4)
    ok = record(tmp_path, "B", 5)
    mismatches = [
        record(tmp_path, "A", 8, setup=9),
        record(tmp_path, "A", 9, view="TOP"),
        record(tmp_path, "B", 10, source="Camera"),
    ]
    record(tmp_path, None, 77)
    token, setup = details(tmp_path)
    planned = lot.plan(lot.inventory(tmp_path).entries, setup, LOTS)
    by_key = {r.key: r.reason for r in planned}
    assert by_key[later] == lot.REPEAT and by_key[old] == by_key[ok] == lot.PENDING
    assert all(by_key[k] == lot.CONFLICT for k in (other, duplicate, reused))
    assert all(by_key[k] == lot.OTHER for k in mismatches)
    a, b = lot.compare(tmp_path, token, setup, LOTS, {old: FULL, ok: FULL}, independent=True)
    assert a.usable == 0 and b.usable == 1 and len(planned) == 9
    with pytest.raises(ValueError):
        lot.compare(tmp_path, token, setup, LOTS, {later: FULL}, independent=True)


@pytest.mark.parametrize(
    "box", [None, (), (1, 2, 3, 4), (-1, 5, 50, 80), (True, 0, 100, 100), (0, 0, 101, 50)]
)
def test_bad_marks_cannot_contribute(tmp_path, box):
    keys = series(tmp_path)
    token, setup = details(tmp_path)
    with pytest.raises(ValueError):
        lot.compare(tmp_path, token, setup, LOTS, {keys[0]: box}, independent=True)


def test_same_lot_missing_consent_stale_version_and_expiry(tmp_path, clock):
    keys = series(tmp_path)
    token, setup = details(tmp_path)
    boxes = dict.fromkeys(keys, FULL)
    for pair in (("A", "A"), ("A", "Q"), ("A",)):
        with pytest.raises(ValueError):
            lot.compare(tmp_path, token, setup, pair, boxes, independent=True)
    for value in (False, None, 1):
        with pytest.raises(ValueError):
            lot.compare(tmp_path, token, setup, LOTS, boxes, independent=value)
    with pytest.raises(ValueError):
        lot.compare(tmp_path, token, setup, LOTS, {}, independent=True)
    clock(30)
    with pytest.raises(store.StorageError):
        lot.compare(tmp_path, token, setup, LOTS, boxes, independent=True)
    token, setup = details(tmp_path)
    groups = lot.compare(tmp_path, token, setup, LOTS, boxes, independent=True)
    assert all(g.usable == 2 for g in groups)
    clock(90)
    assert not lot.inventory(tmp_path).entries
    with pytest.raises(store.StorageError):
        lot.compare(tmp_path, token, setup, LOTS, boxes, independent=True)


def test_current_role_required(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["supervisor"]):
        keys = series(tmp_path)
        token, setup = details(tmp_path)
        groups = lot.compare(
            tmp_path, token, setup, LOTS, dict.fromkeys(keys, FULL), independent=True
        )
        assert all(g.counts[0] == 2 for g in groups)
    for role in ("reader", "operator", "administrator", "researcher"):
        with access.bind(tmp_path, users[role]), pytest.raises(access.Denied):
            lot.compare(tmp_path, token, setup, LOTS, dict.fromkeys(keys, FULL), independent=True)
