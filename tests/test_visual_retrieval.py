"""Oracle calculations use small integer masks in the original coordinate frame."""

import sqlite3
from dataclasses import replace
from fractions import Fraction

import numpy as np
import pytest
from test_visual_store import clock as clock
from test_visual_store import visual

from factoryvision import retrieval_demo
from factoryvision.inference import visual_retrieval as vr
from factoryvision.inference import visual_store as store

Q = vr.Profile(
    "q",
    "query",
    100,
    1,
    7,
    "research_inference",
    "cashew",
    "Upload",
    "m",
    "h",
    None,
    (1280, 640),
    (128, 128),
    (25, 25, 75, 75),
    0.1,
)
A = replace(Q, key="a", inspection="prior", part=2, saved=1)
B = replace(A, key="b", inspection="older", part=3, saved=2)


def rectangle(x=17, y=18, w=15, h=5, peak=200):
    a = np.zeros((64, 64), dtype=np.uint8)
    a[y : y + h, x : x + w] = peak
    return a.tobytes()


TARGET = rectangle()


def compare(*items, query=Q, target=TARGET):
    grids = {p.key: g for p, g in items}
    return vr.search(
        query, [p for p, _ in items], {**grids, query.key: target}, verified=set(grids)
    )


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"part": None}, vr.GROUP),
        ({"setup": 0}, vr.GROUP),
        ({"part": True}, vr.GROUP),
        ({"artifact": ""}, "Incomplete"),
        ({"source": "unknown"}, "Unknown source"),
        ({"box": (1, 1, 1, 10)}, "Invalid region"),
        ({"key": Q.key}, "Same case"),
        ({"inspection": Q.inspection}, "Same case"),
        ({"part": 1}, "Same physical"),
        ({"saved": 100}, "Not saved"),
        ({"saved": 101}, "Not saved"),
        ({"source": "Batch"}, "Different source"),
        ({"setup": 8}, "Different capture"),
        ({"category": "metalparts"}, "Different category"),
        ({"threshold": 0.0}, "Different model"),
        ({"model": "other"}, "Different model"),
        ({"artifact": "other"}, "Different model"),
        ({"frame": (640, 1280)}, "Different frame"),
        ({"map_size": (32, 32)}, "Different frame"),
        ({"box": (25, 25, 49, 75)}, "Region overlap"),
    ],
)
def test_preflight_has_no_map_dependency(changes, reason):
    p = replace(A, **changes)
    assert vr.exclusion(Q, p).startswith(reason)
    assert not vr.search(Q, [p], {}, verified={p.key}).hits


def test_registration_is_separate_from_location_and_group():
    assert not vr.exclusion(Q, replace(A, box=(25, 25, 50, 75)))
    assert not vr.exclusion(Q, A)
    assert vr.search(replace(Q, setup=None), [A], {}, verified={"a"}).issue == vr.GROUP
    assert vr.search(Q, [A], {}, verified=set()).excluded == (("a", vr.ALIGNMENT),)
    demo = retrieval_demo.example("Earlier maps")[0]
    assert vr.exclusion(Q, demo) == "Different source"


def test_whole_frame_weights_and_version_guard():
    a = vr.describe(Q, rectangle())
    assert a.version == "fv-grid-v1" and a.weights == rectangle(peak=160)
    assert vr.similarity(a, vr.describe(A, rectangle(peak=100))) == Fraction(1, 2)
    with pytest.raises(ValueError, match="version"):
        vr.similarity(a, replace(a, version="mistake"))
    shifted = rectangle(x=20)
    rotated = rectangle(w=5, h=15)
    result = compare((B, rotated), (A, shifted))
    assert result.hits == (vr.Hit("a", Fraction(12, 18)), vr.Hit("b", Fraction(25, 125)))
    away = compare((A, rectangle(x=32)))
    assert not away.hits and "No shared" in away.excluded[0][1]
    clipped = compare((A, rectangle(x=14)))
    assert clipped.hits[0].overlap == Fraction(12, 16)
    assert vr.describe(Q, rectangle(x=0)) is None


@pytest.mark.parametrize(
    "grid",
    [
        None,
        b"bad",
        bytes(4096),
        bytes([170]) * 4096,
        rectangle(peak=31),
        rectangle(w=1, h=3),
        rectangle(16, 16, 32, 32),
    ],
)
def test_weak_signal_in_either_direction(grid):
    assert vr.WEAK in compare((A, rectangle(20)), target=grid).issue
    assert compare((A, grid)).excluded == (("a", vr.WEAK),)
    assert vr.describe(replace(Q, ceiling=0), rectangle()) is None
    assert vr.describe(replace(Q, box=(25, 25, 27, 75)), rectangle()) is None


def test_duplicate_grid_is_excluded_across_groups_before_ranking():
    assert compare((A, rectangle())).excluded == (("a", vr.DUPLICATE),)
    copies = compare((A, rectangle(18)), (replace(B, box=(25, 25, 74, 75)), rectangle(18)))
    assert copies.excluded == (("a", vr.DUPLICATE), ("b", vr.DUPLICATE))
    assert not copies.hits


def test_part_consolidation_then_ambiguity_with_exact_rational_boundary():
    later = replace(B, part=A.part)
    a, b = (A, rectangle(18)), (later, rectangle(18))
    assert compare(a, b) == compare(b, a)
    assert compare(a, b).hits == (vr.Hit("b", Fraction(14, 16)),)
    assert compare(a, (later, rectangle(19))).hits[0].key == "a"
    # Exact 2 percentage point gap. Neither alternative is automatically preferred.
    a, b = (A, rectangle(peak=215)), (B, rectangle(peak=220))
    result = compare(b, a, target=rectangle(peak=250))
    assert result == compare(a, b, target=rectangle(peak=250))
    assert result.alternatives == 2 and result.hits[0].key == "a"
    assert compare((A, rectangle(peak=210)), b, target=rectangle(peak=250)).alternatives == 0
    assert compare((A, rectangle(18)), (B, rectangle(16))).alternatives == 2


def test_generated_scenarios():
    with pytest.raises(ValueError):
        retrieval_demo.example("undocumented")
    normal, close, weak, pose = [
        retrieval_demo.example(name)[3] for name in retrieval_demo.SCENARIOS
    ]
    assert [h.key for h in normal.hits] == ["A", "B", "C"] and len(normal.excluded) == 4
    assert close.alternatives == 2
    assert not weak.hits and vr.WEAK in weak.issue
    assert not pose.hits and vr.ALIGNMENT in dict(pose.excluded).values()


def seed(root, part, grid, setup=7):
    v = visual()
    return store.save(
        root, replace(v, info=replace(v.info, part=part, setup=setup), grid=grid), permitted=True
    )


def test_batch_read_no_crops_expiry_stale_selection(tmp_path, clock, monkeypatch):
    a = seed(tmp_path, 2, rectangle(18))
    clock(1)
    q = seed(tmp_path, 1, rectangle())
    snapshot = store.inventory(tmp_path)
    assert vr.Profile.from_entry(snapshot.entries[0]).part == 1
    trace = []
    real_connect = sqlite3.connect

    def connect(*args, **kwargs):
        db = real_connect(*args, **kwargs)
        db.set_trace_callback(trace.append)
        return db

    monkeypatch.setattr(sqlite3, "connect", connect)
    assert store.load_grids(tmp_path, snapshot.token, [q]) == {q: rectangle()}
    queries = [stmt for stmt in trace if "grid FROM" in stmt]
    assert len(queries) == 1 and "crop" not in queries[0] and a not in queries[0]
    assert store.inventory(tmp_path) == snapshot
    for invalid in [[], [q, q], [q, "missing"]]:
        with pytest.raises(store.StorageError, match="selected"):
            store.load_grids(tmp_path, snapshot.token, invalid)
    clock(30)
    with pytest.raises(store.StorageError, match="changed"):
        store.load_grids(tmp_path, snapshot.token, [q, a])
    clock(31)
    latest = store.inventory(tmp_path)
    assert not any(e.has_crop for e in latest.entries)
    assert store.load_grids(tmp_path, latest.token, [q, a]) == {a: rectangle(18), q: rectangle()}
    clock(90)
    with pytest.raises(store.StorageError, match="changed"):
        store.load_grids(tmp_path, latest.token, [q, a])
    assert [e.key for e in store.inventory(tmp_path).entries] == [q]
