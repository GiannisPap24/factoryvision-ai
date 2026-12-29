"""Persist bounded team decisions without mutating saved evidence or its retention."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import date

import pytest
from test_visual_store import START, add, visual
from test_visual_store import clock as clock

from factoryvision.inference import follow_up as flow
from factoryvision.inference import visual_store as store

S = flow.State
OPEN = flow.Plan(S.OPEN, 7, "High", date(2026, 1, 2))
REVIEW = replace(OPEN, state=S.REVIEW)
RESOLVED = replace(OPEN, state=S.RESOLVED, outcome=flow.OUTCOMES[1])


def change(root, key, plan):
    store.follow_up(root, store.inventory(root).token, key, plan, confirmed=True)
    return next(e for e in store.inventory(root).entries if e.key == key)


def version(root):
    with closing(sqlite3.connect(root / store.FILE)) as db:
        return db.execute("PRAGMA user_version").fetchone()[0]


def test_upgrade_only_after_validated_consent_and_no_rewriting(tmp_path, clock):
    sample = visual()
    key = store.save(tmp_path, sample, permitted=True)
    old = store.inventory(tmp_path)
    assert not old.entries[0].history and old.entries[0].current is None
    store.expire(tmp_path)
    for permitted in (False, None, 1):
        with pytest.raises(store.StorageError, match="Confirm"):
            store.follow_up(tmp_path, old.token, key, OPEN, confirmed=permitted)
    with pytest.raises(store.StorageError):
        change(tmp_path, key, REVIEW)
    assert version(tmp_path) == 1
    current = change(tmp_path, key, OPEN)
    assert version(tmp_path) == 2 and current.history == (flow.Change(START, OPEN),)
    clock(1)
    assert not current.current.overdue(store.today())
    clock(2)
    assert current.current.overdue(store.today())
    change(tmp_path, key, REVIEW)
    resolved = change(tmp_path, key, RESOLVED)
    assert not resolved.current.overdue(store.today())
    with pytest.raises(store.StorageError):
        change(tmp_path, key, replace(OPEN, state=S.REOPENED))
    again = flow.Plan(S.REOPENED, 23, "Low", date(2026, 1, 8))
    change(tmp_path, key, again)
    revised = replace(again, state=S.REVIEW)
    change(tmp_path, key, revised)
    closed = replace(revised, state=S.RESOLVED, outcome=flow.OUTCOMES[0])
    last = change(tmp_path, key, closed)
    assert [c.plan for c in last.history] == [OPEN, REVIEW, RESOLVED, again, revised, closed]
    assert last.expires == old.entries[0].expires and last.photo_until == old.entries[0].photo_until
    assert last.info == sample.info and last.version != old.entries[0].version
    assert store.load(tmp_path, store.inventory(tmp_path).token, key) == sample
    with pytest.raises(store.StorageError, match="already saved"):
        store.save(tmp_path, sample, permitted=True)
    with pytest.raises(store.StorageError, match="changed"):
        store.remove(tmp_path, old.token, key, confirmed=True)


@pytest.mark.parametrize(
    "plan",
    [
        None,
        REVIEW,
        RESOLVED,
        replace(OPEN, state="Open"),
        replace(OPEN, team=True),
        replace(OPEN, team=0),
        replace(OPEN, team=10000),
        replace(OPEN, team="owner"),
        replace(OPEN, priority="Do this"),
        replace(OPEN, due="2026-01-01"),
        replace(OPEN, due=date(2025, 12, 31)),
        replace(OPEN, due=date(2026, 4, 1)),
        replace(OPEN, outcome="private"),
    ],
)
def test_untrusted_or_illegal_first_changes(tmp_path, clock, plan):
    key = add(tmp_path)
    with pytest.raises(store.StorageError):
        change(tmp_path, key, plan)
    assert version(tmp_path) == 1 and not store.inventory(tmp_path).entries[0].history


def test_invalid_transitions_and_reserve_for_closure(tmp_path, clock, monkeypatch):
    key = add(tmp_path)
    monkeypatch.setattr(flow, "MAX_CHANGES", 4)
    change(tmp_path, key, OPEN)
    for invalid in [OPEN, RESOLVED, replace(OPEN, state=S.REOPENED)]:
        with pytest.raises(store.StorageError):
            change(tmp_path, key, invalid)
    change(tmp_path, key, replace(OPEN, team=4))
    with pytest.raises(store.StorageError, match="reserved"):
        change(tmp_path, key, OPEN)
    change(tmp_path, key, REVIEW)
    for invalid in [replace(RESOLVED, team=5), replace(RESOLVED, outcome="note"), OPEN]:
        with pytest.raises(store.StorageError):
            change(tmp_path, key, invalid)
    assert len(change(tmp_path, key, RESOLVED).history) == 4
    with pytest.raises(store.StorageError, match="reserved"):
        change(tmp_path, key, replace(OPEN, state=S.REOPENED))


def test_racing_handoffs_cannot_overwrite_or_duplicate(tmp_path, clock):
    key = add(tmp_path)
    old = store.inventory(tmp_path)

    def attempt(number):
        try:
            store.follow_up(tmp_path, old.token, key, replace(OPEN, team=number), confirmed=True)
            return True
        except store.StorageError as e:
            assert "changed" in str(e)
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(attempt, range(1, 5))) == 1
    assert len(store.inventory(tmp_path).entries[0].history) == 1


def count(root):
    with closing(sqlite3.connect(root / store.FILE)) as db:
        return db.execute("SELECT COUNT(*) FROM fv_follow_up").fetchone()[0]


def test_atomic_expiry_pin_and_deletion(tmp_path, clock):
    old = add(tmp_path)
    ref = add(tmp_path)
    change(tmp_path, old, OPEN)
    change(tmp_path, ref, OPEN)
    clock(5)
    store.pin(tmp_path, store.inventory(tmp_path).token, ref, confirmed=True)
    clock(30)
    assert not any(e.has_crop for e in store.inventory(tmp_path).entries)
    assert count(tmp_path) == 2
    clock(90, -1)
    stale = store.inventory(tmp_path)
    clock(90)
    with pytest.raises(store.StorageError):
        store.follow_up(tmp_path, stale.token, old, REVIEW, confirmed=True)
    assert count(tmp_path) == 1
    remaining = store.inventory(tmp_path).entries[0]
    assert remaining.key == ref and remaining.current == OPEN
    clock(185)
    store.expire(tmp_path)
    assert count(tmp_path) == 0
    clock(0)
    for key in [add(tmp_path), add(tmp_path)]:
        change(tmp_path, key, OPEN)
    store.remove(tmp_path, store.inventory(tmp_path).token, key, confirmed=True)
    assert count(tmp_path) == 1
    store.remove(tmp_path, store.inventory(tmp_path).token, None, confirmed=True)
    assert count(tmp_path) == 0


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE fv_follow_up SET team=0",
        "UPDATE fv_follow_up SET stamp=0",
        "UPDATE fv_follow_up SET revision=2",
        "UPDATE fv_follow_up SET due='20260102'",
        "UPDATE fv_follow_up SET identity='foreign'",
        "UPDATE fv_follow_up SET state='private content'",
        "UPDATE fv_follow_up SET state='Resolved'",
        "PRAGMA user_version=1",
        "CREATE TABLE unexpected(note TEXT)",
    ],
)
def test_invalid_history_or_schema_fails_closed(tmp_path, clock, sql):
    change(tmp_path, add(tmp_path), OPEN)
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db, db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute(sql)
    with pytest.raises(store.StorageError, match="unavailable") as err:
        store.inventory(tmp_path)
    assert "private content" not in str(err.value)


def test_upgrade_failure_rolls_back_schema_and_assignment(tmp_path, clock, monkeypatch):
    key = add(tmp_path)
    old = store.inventory(tmp_path)
    with monkeypatch.context() as patch:
        # Force the first child insert to fail after creating the new table.
        patch.setattr(
            store,
            "_FOLLOW_UP",
            store._FOLLOW_UP.replace(
                "team INTEGER NOT NULL", "team INTEGER NOT NULL CHECK(team<0)"
            ),
        )
        with pytest.raises(store.StorageError, match="unavailable"):
            change(tmp_path, key, OPEN)
    assert version(tmp_path) == 1 and store.inventory(tmp_path) == old
    change(tmp_path, key, OPEN)
    store.remove(tmp_path, store.inventory(tmp_path).token, key, confirmed=True)
    add(tmp_path)
    current = store.inventory(tmp_path)
    assert current.schema_version == 2 and not current.entries[0].history


def test_deadline_and_retention_are_independent(tmp_path, clock):
    key = add(tmp_path)
    due = date(2026, 1, 1)
    change(tmp_path, key, replace(OPEN, due=due))
    clock(1, -1)
    current = store.inventory(tmp_path).entries[0]
    assert not current.current.overdue(store.today())
    clock(1)
    assert current.current.overdue(store.today())
    store.pin(tmp_path, store.inventory(tmp_path).token, key, confirmed=True)
    extended = replace(OPEN, due=date(2026, 6, 30))
    assert change(tmp_path, key, extended).current == extended
    clock(30)
    assert not store.inventory(tmp_path).entries[0].has_crop
    with pytest.raises(store.StorageError, match="expiry"):
        change(tmp_path, key, replace(extended, due=date(2026, 7, 1)))
