"""One human before/after record per traced case. No full frame or inferred outcome."""

from dataclasses import astuple, dataclass
from uuid import uuid4

from PIL import Image

from factoryvision.inference import inspection_access as access
from factoryvision.inference import traceability as trace
from factoryvision.inference import uploads
from factoryvision.inference.probe_accounts import valid_alias
from factoryvision.inference.visual_case import MAX_CROP, validate_box

ACTIONS = (
    "Cleaning",
    "Polishing",
    "Adjustment",
    "Reassembly",
    "Component replacement",
    "Surface repair",
    "Other rework",
)
CONCLUSIONS = ("No longer visible", "Improved, still visible", "Unchanged", "Worse", "Inconclusive")
_PARENTS = {"manual": ("manual_cases", "id"), "visual": ("fv_visual", "identity")}


class ReinspectionError(ValueError):
    """Fixed diagnostics for capture or record problems."""


def _check(ok, message="Reinspection unavailable. Check the original case."):
    if not ok:
        raise ReinspectionError(message)


@dataclass(frozen=True)
class Decision:
    production: trace.Trace
    action: str
    conclusion: str
    same_part: bool
    comparable: bool
    aligned: bool
    permitted: bool
    confirmed: bool


@dataclass(frozen=True)
class Report:
    saved: int
    author: str | None
    action: str
    conclusion: str
    production: trace.Trace


def check_match(link, after):
    _check(
        type(link) is trace.Link and type(after) is trace.Trace, "Both views need production codes."
    )
    after.validate()
    before = link.trace
    _check(before.item == after.item, "Product, lot and serial must match exactly.")
    _check(
        (before.view, before.line, before.station) == (after.view, after.line, after.station),
        "Use the original view, line and station. A different shift is allowed.",
    )


def project(reference, before, payload):
    """Repeat the original fixed-frame projection. No registration or resampling to fit."""
    image = uploads.decode_upload(payload)
    _check(image.size == reference.frame, "Retake at the original frame size and orientation.")
    if reference.source == "Batch":
        from factoryvision.inference.batch import DISPLAY_SIDE

        image.thumbnail((DISPLAY_SIDE, DISPLAY_SIDE), Image.Resampling.BILINEAR)
    validate_box(reference.box)
    coords = tuple(
        round(n * side / 100) for n, side in zip(reference.box, image.size * 2, strict=True)
    )
    after = image.crop(coords)
    after.thumbnail((MAX_CROP, MAX_CROP), Image.Resampling.BILINEAR)
    _check(
        after.size == before.size == reference.crop_size, "Region size changed. Retake the image."
    )
    _check(
        before.tobytes() != after.tobytes(),
        "Identical crops. A distinct post-repair view is required.",
    )
    for crop in (before, after):
        _check(
            min(crop.size) > 1 and any(a != b for a, b in crop.getextrema()),
            "No alignment detail. Use a region with visible landmarks.",
        )
    return after


def _schema(kind):
    table, key = _PARENTS[kind]
    return f"""CREATE TABLE fv_reinspection (
    parent TEXT PRIMARY KEY REFERENCES {table}({key}) ON DELETE CASCADE,
    saved INTEGER NOT NULL, author TEXT, action TEXT NOT NULL, conclusion TEXT NOT NULL,
    product TEXT NOT NULL, lot TEXT NOT NULL, serial TEXT NOT NULL,
    line TEXT NOT NULL, shift TEXT NOT NULL, station TEXT NOT NULL,
    view TEXT NOT NULL, method TEXT NOT NULL,
    crop BLOB CHECK(length(crop)<=196608)
) STRICT"""


def enabled(db):
    return trace.case_version(db) >= 20


def schema_matches(db, kind, expected):
    if enabled(db):
        expected = [*expected, _schema(kind)]
    return trace.check_schema(db, kind, expected)


def expire(db, kind, regions, cutoff, limit, originals=()):
    """Check all sealed references before dropping either side of a pair."""
    table, key = _PARENTS[kind]
    active = enabled(db)
    if regions is not None:
        live = list(originals)
        if active:
            rows = db.execute(
                f"SELECT r.crop,p.saved FROM fv_reinspection r LEFT JOIN {table} p "
                f"ON r.parent=p.{key} WHERE r.crop IS NOT NULL LIMIT ?",
                (limit + 1,),
            ).fetchall()
            _check(len(rows) <= limit)
            live.extend(rows)
        regions.verify_index([token for token, _ in live])
        for token, saved in live:
            if saved <= cutoff:
                regions.discard(token)
    if active:
        db.execute(
            f"UPDATE fv_reinspection SET crop=NULL WHERE crop IS NOT NULL AND "
            f"parent IN (SELECT {key} FROM {table} WHERE saved<=?)",
            (cutoff,),
        )


def discard(db, regions, key):
    if regions is None or not enabled(db):
        return
    sql = "SELECT crop FROM fv_reinspection WHERE crop IS NOT NULL"
    rows = db.execute(sql) if key is None else db.execute(sql + " AND parent=?", (key,))
    for (token,) in rows:
        regions.discard(token)


def listing(db, limit):
    if not enabled(db):
        return {}
    rows = db.execute(
        "SELECT parent,saved,author,action,conclusion,product,lot,serial,line,shift,station,"
        "view,method,length(crop) FROM fv_reinspection LIMIT ?",
        (limit + 1,),
    ).fetchall()
    _check(len(rows) <= limit)
    return {row[0]: row[1:] for row in rows}


def report(row, production, original, now, has_crop, size, lifetime):
    if row is None:
        return None
    saved, author, action, conclusion, *fields, length = row
    _check(original < saved <= now and saved < original + lifetime)
    _check(valid_alias(author) if access.attributed_rows() else author is None)
    _check(action in ACTIONS and conclusion in CONCLUSIONS)
    after = trace.Trace(*fields)
    check_match(production, after)
    expected = 16 if access.attributed_rows() else size[0] * size[1] * 3
    _check(length == (expected if has_crop else None))
    return Report(saved, author, action, conclusion, after)


def load(db, regions, key, size):
    _check(enabled(db))
    row = db.execute("SELECT crop FROM fv_reinspection WHERE parent=?", (key,)).fetchone()
    _check(row and row[0] is not None, "No retained post-repair region.")
    raw = row[0] if regions is None else regions.load(row[0])
    _check(len(raw) == size[0] * size[1] * 3)
    return Image.frombytes("RGB", size, raw)


def save(db, regions, kind, now, parent, before, payload, decision):
    """Called under the case store's write lock after checking its live version and role."""
    _check(type(decision) is Decision)
    _check(
        all(
            value is True
            for value in (
                decision.same_part,
                decision.comparable,
                decision.aligned,
                decision.permitted,
                decision.confirmed,
            )
        ),
        "Confirm the part, capture, alignment and retention.",
    )
    _check(type(decision.action) is str and decision.action in ACTIONS)
    _check(type(decision.conclusion) is str and decision.conclusion in CONCLUSIONS)
    _check(parent.has_crop and parent.saved < now and parent.repair is None)
    check_match(parent.production, decision.production)
    reference = parent if kind == "manual" else parent.info
    after = project(reference, before, payload)
    version = trace.version(db)
    if not enabled(db):
        _check(trace.case_version(db) in (11, 12))
        db.execute(_schema(kind))
        db.execute(f"PRAGMA user_version={version + 10}")
    raw = after.tobytes()
    db.execute(
        "INSERT INTO fv_reinspection VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            parent.key,
            now,
            access.actor(),
            decision.action,
            decision.conclusion,
            *astuple(decision.production),
            regions.save(raw) if regions is not None else raw,
        ),
    )
    table, key = _PARENTS[kind]
    db.execute(f"UPDATE {table} SET version=? WHERE {key}=?", (uuid4().hex, parent.key))
