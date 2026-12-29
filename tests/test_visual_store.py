"""Visual retention, using generated frames and an injected UTC clock only."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from test_review import TIME, records

from factoryvision.demo import build_demo
from factoryvision.inference import review
from factoryvision.inference import visual_case as case
from factoryvision.inference import visual_store as store

START = 1767225600000000
OPTIONS = dict(box=(25, 25, 75, 75), tag=case.FOLLOW_UP, part=45, setup=7)


@pytest.fixture
def clock(monkeypatch):
    stamp = [START]
    monkeypatch.setattr(store, "_now", lambda: stamp[0])

    def advance(days, us=0):
        stamp[0] = START + days * store.DAY + us

    return advance


def sample():
    record = review.revise(
        records()[0], review.Decision.NEEDS_FURTHER_REVIEW, "Private observation omitted", TIME
    )
    e = record.evidence
    original = np.full((640, 1280, 3), 23, dtype=np.uint8)
    original[160:480, 320:960, :] = 194
    raw = np.zeros((128, 128), dtype=np.float32)
    raw[32:64, 32:64] = 0.5
    return record, SimpleNamespace(
        original=original,
        spatial=raw,
        model_id=e.model_id,
        score=e.score,
        threshold=e.threshold,
        above_threshold=e.research_flag,
        artifact_sha256=e.artifact_sha256,
    )


def visual():
    record, result = sample()
    return case.prepare(record, "Upload", result, **OPTIONS)


def add(root):
    return store.save(root, visual(), permitted=True)


def test_projection_and_explicit_private_single_snapshot(tmp_path, clock):
    store.expire(tmp_path)
    assert store.inventory(tmp_path).entries == ()
    assert not list(tmp_path.iterdir())
    record, result = sample()
    value = case.prepare(record, "Camera", result, **OPTIONS)
    assert value.thumbnail().size == (256, 128)
    assert value.thumbnail().getextrema() == ((194, 194),) * 3
    assert value.info.brightness == 194 and value.info.frame == (1280, 640)
    assert value.info.map_size == (128, 128) and value.info.ceiling == 0.5
    assert len(value.grid) == 4096 and max(value.grid) == 255 and min(value.grid) == 0
    assert case.map_image(value.grid, value.info.frame).size == (256, 128)
    assert value.info.source == "Camera"
    for permission in (False, None, 1):
        with pytest.raises(store.StorageError):
            store.save(tmp_path, value, permitted=permission)
    assert not list(tmp_path.iterdir())
    key = store.save(tmp_path, value, permitted=True)
    view = store.inventory(tmp_path)
    assert len(view.entries) == 1 and view.file_bytes >= len(value.crop)
    assert store.load(tmp_path, view.token, key) == value
    assert store.utc(view.entries[0].saved) == "2026-01-01 00:00:00 UTC"
    assert record.comment.encode() not in (tmp_path / store.FILE).read_bytes()
    assert "comment" not in value.info.to_json() and "original" not in value.info.to_json()
    assert not set(("input_digest", "filename", "pixels")) & set(vars(value.info))
    clock(19)
    with pytest.raises(store.StorageError, match="already saved"):
        store.save(tmp_path, replace(value, info=replace(value.info, part=72)), permitted=True)
    assert store.inventory(tmp_path) == view


def test_exact_expiry_across_sessions_and_stale_confirmations(tmp_path, clock):
    key = add(tmp_path)
    view = store.inventory(tmp_path)
    clock(30, -1)
    assert store.load(tmp_path, view.token, key).crop
    clock(30)
    store.expire(tmp_path)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert db.execute("SELECT crop,length(grid) FROM fv_visual").fetchone() == (None, 4096)
    with pytest.raises(store.StorageError, match="changed"):
        store.load(tmp_path, view.token, key)
    current = store.inventory(tmp_path)
    assert current.token != view.token and not current.entries[0].has_crop
    assert store.load(tmp_path, current.token, key).thumbnail() is None
    clock(90, -1)
    assert store.load(tmp_path, current.token, key).grid
    clock(90)
    assert not store.inventory(tmp_path).entries
    with pytest.raises(store.StorageError):
        store.pin(tmp_path, current.token, key, confirmed=True)
    assert not store.inventory(tmp_path).entries


def test_pin_and_renew_never_restore_or_extend_crop(tmp_path, clock):
    key = add(tmp_path)
    view = store.inventory(tmp_path)
    clock(3)
    store.pin(tmp_path, view.token, key, confirmed=True)
    current = store.inventory(tmp_path)
    (entry,) = current.entries
    assert entry.expires == START + 183 * store.DAY and entry.photo_until == START + 30 * store.DAY
    with pytest.raises(store.StorageError, match="changed"):
        store.remove(tmp_path, view.token, key, confirmed=True)
    clock(30)
    assert not store.inventory(tmp_path).entries[0].has_crop
    clock(183, -1)
    current = store.inventory(tmp_path)
    store.pin(tmp_path, current.token, key, confirmed=True)
    renewed = store.inventory(tmp_path)
    assert renewed.entries[0].expires == START + 363 * store.DAY - 1
    assert store.load(tmp_path, renewed.token, key).crop is None
    clock(363, -1)
    store.expire(tmp_path)
    assert not store.inventory(tmp_path).entries


def test_stale_action_commits_due_expiry_even_if_confirmation_is_rejected(tmp_path, clock):
    key = add(tmp_path)
    old = store.inventory(tmp_path)
    clock(30)
    with pytest.raises(store.StorageError, match="changed"):
        store.pin(tmp_path, old.token, key, confirmed=True)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert db.execute("SELECT pinned,crop FROM fv_visual").fetchone() == (None, None)
    clock(90)
    with pytest.raises(store.StorageError, match="changed"):
        store.load(tmp_path, old.token, key)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert db.execute("SELECT count(*) FROM fv_visual").fetchone() == (0,)


def test_snapshot_bound_delete_one_and_all_and_capacity(tmp_path, clock, monkeypatch):
    with pytest.raises(store.StorageError):
        store.remove(tmp_path, "unknown", None, confirmed=True)
    first = add(tmp_path)
    v = store.inventory(tmp_path)
    with pytest.raises(store.StorageError):
        store.remove(tmp_path, v.token, first, confirmed=False)
    with pytest.raises(store.StorageError):
        store.pin(tmp_path, v.token, first, confirmed=1)
    second = add(tmp_path)
    with pytest.raises(store.StorageError, match="changed"):
        store.remove(tmp_path, v.token, None, confirmed=True)
    view = store.inventory(tmp_path)
    monkeypatch.setattr(store, "LIMIT", 2)
    with pytest.raises(store.StorageError, match="full"):
        add(tmp_path)
    with pytest.raises(store.StorageError):
        store.remove(tmp_path, view.token, "unknown", confirmed=True)
    store.remove(tmp_path, view.token, first, confirmed=True)
    current = store.inventory(tmp_path)
    assert [r.key for r in current.entries] == [second]
    store.remove(tmp_path, current.token, None, confirmed=True)
    assert not store.inventory(tmp_path).entries


def test_concurrent_repeats_are_not_extra_cases(tmp_path):
    add(tmp_path)
    value = visual()

    def attempt(_):
        try:
            store.save(tmp_path, value, permitted=True)
        except store.StorageError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(attempt, range(8))) == 1
    assert len(store.inventory(tmp_path).entries) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"box": (0, 0, 100, 100)},
        {"box": (10, 4, 10, 5)},
        {"box": (-1, 5, 11, 45)},
        {"box": (0, 0, 5, 80)},
        {"part": True},
        {"part": 0},
        {"setup": 1000000},
        {"tag": "unbounded note"},
    ],
)
def test_bad_projections_cannot_reach_storage(changes):
    record, result = sample()
    with pytest.raises(case.InvalidCase):
        case.prepare(record, "Upload", result, **(OPTIONS | changes))


def test_wrong_or_pending_source_and_invalid_pixels_rejected(tmp_path):
    record, result = sample()
    for r in (records()[0], review.demo_records(build_demo().report)[0]):
        with pytest.raises(case.InvalidCase):
            case.prepare(r, "Upload", result, **OPTIONS)
    result.score += 1
    with pytest.raises(case.InvalidCase):
        case.prepare(record, "Upload", result, **OPTIONS)
    for array in (np.array([]), np.array([[np.inf]]), np.array([[-2.0]])):
        with pytest.raises(case.InvalidCase):
            case.compact_map(array)
    for v in (
        replace(visual(), grid=b"bad"),
        replace(visual(), crop=None),
        replace(visual(), crop=b"x"),
    ):
        with pytest.raises(case.InvalidCase):
            store.save(tmp_path, v, permitted=True)
    assert not (tmp_path / store.FILE).exists()


def test_review_does_not_assign_a_verified_label():
    d = review.Decision
    assert not case.tags(d.NOT_REVIEWED, True)
    assert "Suspected miss" in case.tags(d.DISAGREES_WITH_RESULT, False)
    assert "Suspected false alarm" in case.tags(d.DISAGREES_WITH_RESULT, True)
    assert "Observed normal" in case.tags(d.AGREES_WITH_RESULT, False)
    assert "Observed defect" in case.tags(d.AGREES_WITH_RESULT, True)
    assert "Suspected miss" not in case.tags(d.DISAGREES_WITH_RESULT, None)


@pytest.mark.parametrize("suffix", ["", "-journal", "-wal", "-shm"])
def test_hardlinked_file_or_sidecar_refused(tmp_path, suffix):
    victim = tmp_path / "other"
    victim.write_bytes(b"untouched")
    path = tmp_path / store.FILE
    path.parent.mkdir()
    path.with_name(path.name + suffix).hardlink_to(victim)
    with pytest.raises(store.StorageError):
        store.expire(tmp_path)
    assert victim.read_bytes() == b"untouched"


def test_reject_foreign_store_and_stale_database_without_exposing_contents(tmp_path):
    path = tmp_path / store.FILE
    path.parent.mkdir()
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE unrelated(secret TEXT)")
    for payload in (path.read_bytes(), b"untrusted folder name"):
        path.write_bytes(payload)
        for action in (store.expire, store.inventory, add):
            with pytest.raises(store.StorageError) as err:
                action(tmp_path)
            assert "untrusted" not in str(err.value)
            assert path.read_bytes() == payload


def test_corrupt_info_blocks_display(tmp_path):
    add(tmp_path)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db, db:
        db.execute("UPDATE fv_visual SET details='private host details'")
    with pytest.raises(store.StorageError) as err:
        store.inventory(tmp_path)
    assert "private host" not in str(err.value)
