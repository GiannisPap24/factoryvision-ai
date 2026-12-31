"""Logical 5G records only. Rebuild from fixed schemas, never execute archive SQL."""

import hashlib
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime

from factoryvision.inference import (
    blind_review,
    metal_surface,
    reinspection,
    root_cause,
    surface_annotation,
    surface_map,
    surface_measurement,
    surface_workflow,
)
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import manual_store as manual
from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import traceability as trace
from factoryvision.inference import visual_store as visual
from factoryvision.inference.inspection_vault import check

# The row order is part of the interchange format. Only names and SQL from
# the application are used, including schemas introduced by optional actions.
_STORES = {
    "history": ("fv_inspections", history._SCHEMA, history._APP_ID),
    "manual": ("manual_cases", manual._SCHEMA, manual._APP),
    "visual": ("fv_visual", visual._SCHEMA, visual._APP),
}
_MAX_ROWS = 2_000_000


@dataclass
class Inventory:
    deadline: int
    runs: int = 0
    manual_cases: int = 0
    visual_cases: int = 0
    links: int = 0
    crops: int = 0
    repairs: int = 0
    revisions: int = 0
    blind_records: int = 0
    quality_rules: int = 0
    quality_actions: int = 0


def metadata(state, created, approver):
    """Project identity and bounded activity, excluding every credential field."""
    return [
        created,
        hashlib.sha256(bytes.fromhex(state["station"])).hexdigest(),
        approver,
        [[name, row["role"]] for name, row in sorted(state["accounts"].items())],
        state["events"],
    ]


def validate_metadata(meta):
    created, source, approver, roster, events = meta
    check(type(created) is int and created > 0 and re.fullmatch("[0-9a-f]{64}", source))
    check(type(roster) is list and 2 <= len(roster) <= accounts.MAX_ACCOUNTS)
    roles = dict(roster)
    check(len(roles) == len(roster) and roster == sorted(roster))
    check(all(accounts.valid_alias(a) and r in (*access.ROLES, "administrator") for a, r in roster))
    check(list(roles.values()).count("administrator") == 1 and roles[approver] == "supervisor")
    check(type(events) is list and 0 < len(events) <= access.MAX_EVENTS)
    for stamp, actor, action, result, target in events:
        check(type(stamp) is int and 0 < stamp <= created // 1_000_000)
        check(actor in roles or (actor == "-" and action == "login" and result == "denied"))
        check(re.fullmatch(r"[a-z][a-z._-]{0,63}", action))
        check(result in ("ok", "denied", "failed", "authorized"))
        check(target in roles or target == "" or re.fullmatch("[0-9a-f]{16}", target))
    return roles


def _schema(kind, version):
    name, sql, app_id = _STORES[kind]
    check(type(version) is int and version > 0)
    tables = {name: sql}
    indexes = []
    if kind == "history":
        check(version in (1, 11))
        indexes.append(history._BY_DATE)
    else:
        plain = version
        if kind == "manual" and plain >= 1000:
            plain -= 1000
            tables["fv_surface"] = metal_surface.TABLE
            if plain >= 1000:
                plain -= 1000
                tables["fv_annotations"] = surface_annotation.TABLE
                if plain >= 1000:
                    plain -= 1000
                    tables["fv_line_details"] = surface_measurement.TABLE
                    if plain >= 1000:
                        plain -= 1000
                        tables["fv_surface_maps"] = surface_map.TABLE
                        if plain >= 1000:
                            plain -= 1000
                            tables["fv_quality_rules"] = surface_workflow.RULES
                            tables["fv_quality_steps"] = surface_workflow.STEPS
        if kind == "visual" and plain >= 1000:
            plain -= 1000
            check(plain % 100 >= 10)
            tables["fv_blind"] = visual._BLIND
        if plain >= 100:
            plain -= 100
            tables["fv_causes"] = root_cause._schema(kind)
        check(plain in ((1, 11, 21) if kind == "manual" else (1, 2, 11, 12, 21, 22)))
        if plain % 10 == 2:
            tables["fv_follow_up"] = visual._FOLLOW_UP
        if plain >= 20:
            tables["fv_reinspection"] = reinspection._schema(kind)
    if version % 100 >= 10:
        tables["fv_trace"] = trace._schema(kind)
        indexes.append(trace._INDEX)
    return app_id, tables, indexes


def _tokens(db, kind, tables):
    keys = []
    for table in ("manual_cases", "fv_reinspection", "fv_surface_maps"):
        if table in tables:
            rows = db.execute(f"SELECT crop FROM {table} WHERE crop IS NOT NULL").fetchmany(
                visual.LIMIT + 1
            )
            check(len(rows) <= visual.LIMIT)
            keys.extend(row[0] for row in rows)
    prefix = vault.ManualRegions._PREFIX if kind == "manual" else vault.VisualRepairRegions._PREFIX
    check(len(set(keys)) == len(keys))
    check(all(type(key) is bytes and len(key) == 16 for key in keys))
    return sorted(prefix + key.hex() for key in keys)


def _records(db, kind, version, regions):
    """Emit canonical rows and their exact external crop payloads."""
    check((db is None) == (version == 0))
    yield [kind, version]
    if not version:
        return
    app_id, tables, indexes = _schema(kind, version)
    check(db.execute("PRAGMA application_id").fetchone() == (app_id,))
    check(trace.version(db) == version)
    actual = db.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL").fetchmany(12)
    check(sorted(r[0] for r in actual) == sorted([*tables.values(), *indexes]))
    check(db.execute("PRAGMA integrity_check(1)").fetchone() == ("ok",))
    check(db.execute("PRAGMA foreign_key_check").fetchone() is None)
    for table in tables:
        count = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        check(count <= _MAX_ROWS)
        yield [table, count]
        # History uses insertion order for timestamp ties and its selection digest.
        order = "rowid" if table == "fv_inspections" else "1,2"
        for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
            yield list(row)
    for key in _tokens(db, kind, tables):
        yield [key, regions(key)]


def capture(outer, state):
    """Read each station store once under the same lock, without housekeeping."""
    expected = {"access"}
    check(outer.execute("PRAGMA integrity_check(1)").fetchone() == ("ok",))
    check(outer.execute("SELECT part FROM sealed WHERE kind='access'").fetchmany(2) == [(0,)])

    def region(key):
        expected.add(key)
        check(state["stores"][key][1] == 1)
        return bytes(vault._read(outer, state, key))

    for kind in _STORES:
        with vault.payload(outer, state, kind, False) as (db, _):
            if db is not None:
                expected.add(kind)
                db.execute("PRAGMA query_only=ON")
                db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 262144)
            yield from _records(db, kind, trace.version(db) if db is not None else 0, region)
    check(expected == {"access", *state["stores"]})
    check(outer.execute("SELECT COUNT(DISTINCT kind) FROM sealed").fetchone() == (len(expected),))
    for key, (_, parts, _) in state["stores"].items():
        check(
            outer.execute("SELECT min(part),max(part) FROM sealed WHERE kind=?", (key,)).fetchone()
            == (0, parts - 1)
        )


def _history(db, now, result):
    for row in db.execute("SELECT * FROM fv_inspections"):
        run = history._decode(row)
        check(datetime.fromisoformat(run.recorded).timestamp() <= now / 1_000_000)
        links = trace.for_parent(db, run.run_id)
        if links:
            trace.validate(
                {k: link.trace for k, link in links.items()}, (m.image_id for m in run.measurements)
            )
        result.runs += 1


def _cases(db, kind, now, result, blobs):
    if kind == "visual":
        view = visual._inventory(db, now)
        blind_review._records(db, view)
        cases = view.entries
        result.visual_cases = len(cases)
        for case in cases:
            grid, crop = db.execute(
                "SELECT grid,crop FROM fv_visual WHERE identity=?", (case.key,)
            ).fetchone()
            visual.Visual(case.info, grid, crop).validate()
            check(case.has_crop == (now < case.photo_until))
            check(now < case.expires)
            result.deadline = min(result.deadline, case.expires)
    else:
        rows = db.execute(f"SELECT {manual._FIELDS} FROM manual_cases").fetchmany(visual.LIMIT + 1)
        check(len(rows) <= visual.LIMIT)
        links = trace.for_cases(db, visual.LIMIT)
        reports = reinspection.listing(db, visual.LIMIT)
        causes = root_cause.histories(db, now, visual.LIMIT)
        surfaces = metal_surface.records(db, trace.version(db), visual.LIMIT)
        annotations = surface_annotation.records(db, visual.LIMIT)
        maps = surface_map.records(db, annotations, visual.LIMIT)
        rules, steps = surface_workflow.histories(db, now, visual.LIMIT)
        cases = [
            manual._decode(
                row,
                now,
                links.pop((row[0], trace.SINGLE), None),
                reports.pop(row[0], None),
                causes.pop(row[0], ()),
                surfaces.pop(row[0], None),
                annotations.pop(row[0], None),
                maps.pop(row[0], None),
                rules,
                steps.pop(row[0], ()),
            )
            for row in rows
        ]
        check(
            not links
            and not reports
            and not causes
            and not surfaces
            and not annotations
            and not maps
            and not steps
        )
        result.manual_cases = len(cases)
        for case in cases:
            result.deadline = min(result.deadline, case.saved + visual.ORDINARY)
    prefix = vault.ManualRegions._PREFIX if kind == "manual" else vault.VisualRepairRegions._PREFIX
    for case in cases:
        if case.has_crop:
            result.deadline = min(result.deadline, case.saved + visual.PHOTO)
            result.crops += 1
            size = case.crop_size if kind == "manual" else case.info.crop_size
            expected = 3 * size[0] * size[1]
            if kind == "manual":
                check(len(blobs[prefix + manual._stored(db, case.key).hex()]) == expected)
                if case.additional:
                    length = surface_map.byte_count(case.frame, case.box, case.additional)
                    if length:
                        token = surface_map.payload(db, case.key)
                        check(len(blobs[prefix + token.hex()]) == length)
                        result.crops += len(surface_map.regions(case.box, case.additional))
            if case.repair:
                (token,) = db.execute(
                    "SELECT crop FROM fv_reinspection WHERE parent=?", (case.key,)
                ).fetchone()
                check(len(blobs[prefix + token.hex()]) == expected)
                result.crops += 1


def _validate(db, kind, tables, meta, result, blobs):
    roles = dict(meta[3])
    for table, field in (
        ("manual_cases", "author"),
        ("manual_cases", "reviewer"),
        ("fv_trace", "operator"),
        ("fv_reinspection", "author"),
        ("fv_causes", "actor"),
        ("fv_quality_rules", "actor"),
        ("fv_quality_steps", "actor"),
        ("fv_blind", "actor"),
    ):
        if table in tables:
            for (name,) in db.execute(f"SELECT DISTINCT {field} FROM {table}"):
                check((field == "reviewer" and name is None) or name in roles)
    for table, field in (
        ("fv_trace", "links"),
        ("fv_reinspection", "repairs"),
        ("fv_follow_up", "revisions"),
        ("fv_causes", "revisions"),
        ("fv_quality_rules", "quality_rules"),
        ("fv_quality_steps", "quality_actions"),
        ("fv_blind", "blind_records"),
    ):
        if table in tables:
            (count,) = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
            setattr(result, field, getattr(result, field) + count)
    with access._sealed_format():
        if kind == "history":
            _history(db, meta[0], result)
        else:
            _cases(db, kind, meta[0], result, blobs)


def rebuild(records, meta, result, destination=None):
    """Consume only bounded logical rows, optionally resealing into a NEW vault."""
    for kind in _STORES:
        label, version = next(records)
        check(label == kind and type(version) is int)
        if version == 0:
            yield [kind, 0]
            continue
        app_id, tables, indexes = _schema(kind, version)
        with closing(sqlite3.connect(":memory:")) as db:
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 262144)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA max_page_count=32768")
            db.execute(f"PRAGMA application_id={app_id}")
            db.execute(f"PRAGMA user_version={version}")
            for table, sql in tables.items():
                db.execute(sql)
                name, count = next(records)
                check(name == table and type(count) is int and 0 <= count <= _MAX_ROWS)
                columns = len(db.execute(f"SELECT * FROM {table} LIMIT 0").description)
                insert = f"INSERT INTO {table} VALUES ({','.join('?' * columns)})"
                for _ in range(count):
                    row = next(records)
                    check(type(row) is list and len(row) == columns)
                    db.execute(insert, row)
            for sql in indexes:
                db.execute(sql)
            db.commit()
            blobs = {}
            for key in _tokens(db, kind, tables):
                supplied, data = next(records)
                check(supplied == key and type(data) is bytes and 0 < len(data) <= 196608)
                blobs[key] = data
            _validate(db, kind, tables, meta, result, blobs)
            yield from _records(db, kind, version, blobs.__getitem__)
            if destination is not None:
                vault._store(*destination, kind, db.serialize())
                for key, data in blobs.items():
                    vault._store(*destination, key, data)
    check(result.runs + result.visual_cases + result.manual_cases + result.quality_rules > 0)
