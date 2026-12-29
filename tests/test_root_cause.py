"""Synthetic case-level investigations, schema transitions and coverage denominators."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace

import pytest
from test_follow_up import OPEN, change
from test_inspection_access import station as station
from test_manual_inspection import add
from test_reinspection import DECISION, archive, original, picture
from test_traceability import ITEM, matches
from test_visual_store import START, visual
from test_visual_store import clock as clock

from factoryvision.inference import cause_analysis as analysis
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history, inspection_vault
from factoryvision.inference import manual_store as manual
from factoryvision.inference import root_cause as cause
from factoryvision.inference import visual_store as store

SUSPECT = cause.Finding("Dent", "Suspected", "Tool wear", "Visual observation")
CONFIRM = cause.Finding("Dent", "Confirmed", "Equipment fault", "Machine diagnostics")
UNKNOWN = cause.Finding("Dent", "Unknown", None, "Insufficient evidence")


def assess(root, finding, production=ITEM):
    key = add(root, production=production, observation=manual.Observation(finding.defect, "Major"))
    m = next(m for m in manual.cases(root) if m.key == key)
    manual.investigate(root, key, m.version, finding, acknowledged=True)
    return key


def test_empty_analysis_is_read_only(tmp_path):
    assert analysis.read(tmp_path) == analysis.Sample(0, ())
    assert analysis.pareto([], analysis.DEFECTS) == ()
    with pytest.raises(ValueError):
        analysis.read(tmp_path, "invalid")
    assert not list(tmp_path.iterdir())


def test_history_revisions_after_repair_preserve_identity_and_count_once(tmp_path):
    key = original(tmp_path)
    (m,) = manual.cases(tmp_path)
    manual.reinspect(tmp_path, key, m.version, picture(False), DECISION)
    for expected in [SUSPECT, CONFIRM, UNKNOWN]:
        (current,) = manual.cases(tmp_path)
        manual.investigate(tmp_path, key, current.version, expected, acknowledged=True)
        with pytest.raises(manual.ManualError):
            manual.investigate(tmp_path, key, current.version, SUSPECT, acknowledged=True)
        (current,) = manual.cases(tmp_path)
        assert current.causes[-1].finding == expected
        assert (
            current.repair.production == DECISION.production and current.production == m.production
        )
        assert current.first == m.first and current.saved == m.saved and current.box == m.box
        with pytest.raises(manual.ManualError):
            manual.investigate(tmp_path, key, current.version, expected, acknowledged=True)
        (row,) = analysis.read(tmp_path).cases
        assert (
            row.production == ITEM and row.status == expected.status and row.cause == expected.cause
        )
        assert expected.label in matches(tmp_path)[0].detail
    assert [r.finding for r in current.causes] == [SUSPECT, CONFIRM, UNKNOWN]
    assert all(r.actor is None and r.role == "owner" for r in current.causes)
    assert not analysis.pareto((row,), analysis.CONFIRMED)
    assert not analysis.pareto((row,), analysis.SUSPECTED)
    assert not inspection_history.browse(tmp_path).runs
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (121,)
        assert db.execute("SELECT COUNT(*) FROM fv_causes").fetchone() == (3,)
        manual.remove(tmp_path, key, current.version, confirmed=True)
        assert not db.execute("SELECT * FROM fv_causes").fetchall()
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


@pytest.mark.parametrize(
    "finding",
    [
        None,
        True,
        replace(SUSPECT, defect="Crack"),
        replace(SUSPECT, defect=manual.CLEAR),
        replace(SUSPECT, cause=None),
        replace(SUSPECT, basis="arbitrary note"),
        replace(SUSPECT, status="Accepted"),
        replace(UNKNOWN, cause="Tool wear"),
        replace(CONFIRM, basis="Visual observation"),
        replace(CONFIRM, cause="Unknown"),
        replace(CONFIRM, basis="Insufficient evidence"),
        replace(UNKNOWN, basis="Process records"),
    ],
)
def test_invalid_fields_never_create_table(tmp_path, finding):
    key = add(tmp_path)
    (case,) = manual.cases(tmp_path)
    with pytest.raises(manual.ManualError):
        manual.investigate(tmp_path, key, case.version, finding, acknowledged=True)
    assert manual.cases(tmp_path) == (case,)
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert not db.execute("SELECT 1 FROM sqlite_schema WHERE name='fv_causes'").fetchall()


def test_no_implicit_acknowledgement_or_attribution_to_clear_case(tmp_path):
    key = add(tmp_path, observation=manual.Observation(manual.CLEAR, "None"))
    (case,) = manual.cases(tmp_path)
    assert not case.defect_options and not analysis.read(tmp_path).cases
    with pytest.raises(manual.ManualError):
        manual.investigate(tmp_path, key, case.version, CONFIRM, acknowledged=True)
    key = archive(tmp_path)
    view = store.inventory(tmp_path)
    for value in (False, None, 1):
        with pytest.raises(store.StorageError):
            store.investigate(tmp_path, key, view.token, CONFIRM, acknowledged=value)
    assert store.inventory(tmp_path) == view
    for tag in ("Observed normal", "Suspected false alarm"):
        entry = view.entries[0]
        assert not replace(entry, info=replace(entry.info, tag=tag)).defect_options


def test_metadata_only_pareto_counts_and_group_coverage(tmp_path, monkeypatch):
    add(tmp_path, production=ITEM)
    archive(tmp_path)
    assess(tmp_path, CONFIRM)
    assess(tmp_path, replace(CONFIRM, defect="Crack"), replace(ITEM, product="bolt", shift="PM"))
    assess(tmp_path, replace(CONFIRM, cause="Tool wear"), None)
    assess(tmp_path, SUSPECT, replace(ITEM, line="LINE_4"))
    assess(tmp_path, UNKNOWN, replace(ITEM, line="LINE_4"))
    add(tmp_path, observation=manual.Observation(manual.UNCERTAIN, "Undetermined"))

    def denied(*a, **kw):
        pytest.fail("No thumbnail or model reads")

    monkeypatch.setattr(manual, "load_crop", denied)
    monkeypatch.setattr(store, "load", denied)
    sample = analysis.read(tmp_path)
    rows = sample.cases
    assert sample.retained == 8 and len(rows) == 7
    assert len(analysis.read(tmp_path, "Manual").cases) == 6
    (v,) = analysis.read(tmp_path, "Visual").cases
    assert v.defect is None and v.status == cause.UNASSESSED
    assert analysis.pareto(rows, analysis.DEFECTS) == (
        analysis.Rank("Dent", 5, 5),
        analysis.Rank("Crack", 1, 6),
    )
    assert analysis.pareto(rows, analysis.CONFIRMED) == (
        analysis.Rank("Equipment fault", 2, 2),
        analysis.Rank("Tool wear", 1, 3),
    )
    assert analysis.pareto(rows, analysis.SUSPECTED) == (analysis.Rank("Tool wear", 1, 1),)
    group = analysis.Group
    assert analysis.associations(rows, analysis.DEFECTS, "Dent", "Line") == (
        group("LINE_3", 2, 3, 4),
        group("LINE_4", 2, 2, 2),
    )
    assert analysis.associations(rows, analysis.CONFIRMED, "Equipment fault", "Shift") == (
        group("AM", 1, 3, 5),
        group("PM", 1, 1, 1),
    )
    assert analysis.associations(rows, analysis.CONFIRMED, "Equipment fault", "Production lot") == (
        group("gear.2 / LOT-007", 1, 3, 5),
        group("bolt / LOT-007", 1, 1, 1),
    )
    assert analysis.associations(rows, analysis.SUSPECTED, "Tool wear", "Line") == (
        group("LINE_4", 1, 2, 2),
        group("LINE_3", 0, 2, 4),
    )
    with pytest.raises(ValueError):
        analysis.pareto(rows, "bad")
    with pytest.raises(ValueError):
        analysis.associations(rows, analysis.CONFIRMED, "Tool wear", "bad")


@pytest.mark.parametrize("first", ["assessment", "follow-up", "repair"])
def test_visual_independent_upgrades_work_in_either_order(tmp_path, clock, first):
    key = archive(tmp_path)
    initial = store.inventory(tmp_path)
    baseline = store.load(tmp_path, initial.token, key)
    for i, step in enumerate(
        [first] + [s for s in ("assessment", "follow-up", "repair") if s != first]
    ):
        clock(0, i + 1)
        token = store.inventory(tmp_path).token
        if step == "assessment":
            store.investigate(tmp_path, key, token, SUSPECT, acknowledged=True)
        elif step == "follow-up":
            change(tmp_path, key, OPEN)
        else:
            store.reinspect(tmp_path, key, token, picture(False), DECISION)
    view = store.inventory(tmp_path)
    (entry,) = view.entries
    assert view.schema_version == 122 and entry.current == OPEN and entry.repair
    assert entry.causes[-1].finding == SUSPECT and store.load(tmp_path, view.token, key) == baseline
    with pytest.raises(store.StorageError):
        store.investigate(tmp_path, key, initial.token, CONFIRM, acknowledged=True)
    assert "Tool wear" in matches(tmp_path)[0].detail
    clock(30)
    view = store.inventory(tmp_path)
    assert not view.entries[0].has_crop and view.entries[0].causes == entry.causes
    store.investigate(tmp_path, key, view.token, CONFIRM, acknowledged=True)
    clock(90)
    assert not analysis.read(tmp_path).cases
    with closing(sqlite3.connect(tmp_path / store.FILE)) as db:
        assert not db.execute("SELECT * FROM fv_causes").fetchall()


def test_legacy_store_first_investigation_then_first_trace(tmp_path, clock):
    key = assess(tmp_path, SUSPECT, None)
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (101,)
        other = original(tmp_path)
        assert db.execute("PRAGMA user_version").fetchone() == (111,)
        case = next(c for c in manual.cases(tmp_path) if c.key == other)
        manual.reinspect(tmp_path, other, case.version, picture(False), DECISION)
        assert db.execute("PRAGMA user_version").fetchone() == (121,)
        old = next(c for c in manual.cases(tmp_path) if c.key == key)
        assert not old.production and old.causes
    key = store.save(tmp_path, visual(), permitted=True)
    store.investigate(tmp_path, key, store.inventory(tmp_path).token, UNKNOWN, acknowledged=True)
    assert store.inventory(tmp_path).schema_version == 101
    change(tmp_path, key, OPEN)
    view = store.inventory(tmp_path)
    assert view.schema_version == 102 and not view.entries[0].production
    store.remove(tmp_path, view.token, None, confirmed=True)
    assert not store.inventory(tmp_path).entries


@pytest.mark.parametrize(
    "wrong",
    [
        "revision=2",
        "stamp=1",
        "role='operator'",
        "actor='forged'",
        "status='Confirmed'",
        "defect='Crack'",
        "cause='invalid'",
    ],
)
def test_malformed_persisted_history_is_not_counted(tmp_path, wrong):
    assess(tmp_path, SUSPECT)
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db, db:
        db.execute(f"UPDATE fv_causes SET {wrong}")
    with pytest.raises(manual.ManualError):
        analysis.read(tmp_path)


def test_same_version_concurrent_edits_have_one_winner(tmp_path):
    key = add(tmp_path)
    (case,) = manual.cases(tmp_path)

    def submit(finding):
        try:
            manual.investigate(tmp_path, key, case.version, finding, acknowledged=True)
        except manual.ManualError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(submit, (UNKNOWN, CONFIRM))) == 1
    assert len(manual.cases(tmp_path)[0].causes) == 1


def test_review_role_checks_sealed_audit_and_revocation(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["operator"]):
        key = assess(tmp_path, SUSPECT)
        visual_key = archive(tmp_path)
        view = store.inventory(tmp_path)
        store.investigate(tmp_path, visual_key, view.token, UNKNOWN, acknowledged=True)
        (case,) = manual.cases(tmp_path)
        with pytest.raises(access.Denied):
            manual.investigate(tmp_path, key, case.version, CONFIRM, acknowledged=True)
        with pytest.raises(access.Denied):
            analysis.read(tmp_path)
    for role in ("reader", "administrator", "researcher"):
        with access.bind(tmp_path, users[role]):
            with pytest.raises(access.Denied):
                analysis.read(tmp_path)
            with pytest.raises(access.Denied):
                manual.investigate(tmp_path, key, case.version, UNKNOWN, acknowledged=True)
    with access.bind(tmp_path, users["supervisor"]):
        manual.investigate(tmp_path, key, case.version, CONFIRM, acknowledged=True)
        assert len(analysis.read(tmp_path).cases) == 2
        store.investigate(
            tmp_path, visual_key, store.inventory(tmp_path).token, CONFIRM, acknowledged=True
        )
    with access.bind(tmp_path, users["reader"]):
        (case,) = manual.cases(tmp_path)
        assert [(r.actor, r.role) for r in case.causes] == [
            ("shift-operator", "operator"),
            ("shift-supervisor", "supervisor"),
        ]
        assert case.causes[-1].finding == CONFIRM
    with access.bind(tmp_path, users["operator"]):
        with pytest.raises(manual.ManualError):
            manual.investigate(tmp_path, key, case.version, UNKNOWN, acknowledged=True)
        access.disable(tmp_path, users["administrator"], "shift-operator")
        with pytest.raises(access.Denied):
            store.investigate(
                tmp_path, visual_key, store.inventory(tmp_path).token, UNKNOWN, acknowledged=True
            )
    raw = (tmp_path / inspection_vault.FILE).read_bytes()
    assert not any(t in raw for t in (b"Tool wear", b"Machine diagnostics", b"shift-operator"))
    log = access.activity(tmp_path, users["administrator"])
    for kind in ("manual", "visual"):
        assert any(e[2:4] == (kind + ".confirm_cause", "ok") for e in log)
        assert any(e[2:4] == (kind + ".investigate", "ok") for e in log)


def test_last_revision_reserved_and_late_second_observation(tmp_path, station, monkeypatch):
    users, _ = station
    monkeypatch.setattr(cause, "MAX_REVISIONS", 2)
    now = [START]
    monkeypatch.setattr(manual, "_now", lambda: now[0])
    with access.bind(tmp_path, users["operator"]):
        key = add(tmp_path, request_review=True)
        (case,) = manual.cases(tmp_path)
        manual.investigate(tmp_path, key, case.version, SUSPECT, acknowledged=True)
        (case,) = manual.cases(tmp_path)
        with pytest.raises(manual.ManualError):
            manual.investigate(tmp_path, key, case.version, UNKNOWN, acknowledged=True)
    with access.bind(tmp_path, users["supervisor"]):
        now[0] += 10
        manual.second_review(
            tmp_path, key, case.version, manual.Observation("Crack", "Major"), confirmed=True
        )
        (case,) = manual.cases(tmp_path)
        assert case.defect_options == ("Dent", "Crack")
        with pytest.raises(manual.ManualError):
            cause_bad = replace(case.causes[0], finding=replace(SUSPECT, defect="Crack"))
            with manual._transaction(tmp_path, "view") as (db, stamp, _):
                row = db.execute(f"SELECT {manual._FIELDS} FROM manual_cases").fetchone()
                manual._decode(row, stamp, causes=(cause_bad,))
        manual.investigate(
            tmp_path, key, case.version, replace(CONFIRM, defect="Crack"), acknowledged=True
        )
        (case,) = manual.cases(tmp_path)
        with pytest.raises(manual.ManualError):
            manual.investigate(tmp_path, key, case.version, UNKNOWN, acknowledged=True)
        assert len(case.causes) == 2
