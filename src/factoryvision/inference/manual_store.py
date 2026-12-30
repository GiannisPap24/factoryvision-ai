"""Human observations of a selected region. No model or research result contract."""

import re
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from PIL import Image

from factoryvision.inference import inspection_access as access
from factoryvision.inference import reinspection, root_cause, uploads
from factoryvision.inference import traceability as trace
from factoryvision.inference.probe_accounts import valid_alias
from factoryvision.inference.visual_case import MAX_CROP, InvalidCase, validate_box
from factoryvision.inference.visual_store import LIMIT, ORDINARY, PHOTO, owner_database

FILE = Path(".factoryvision") / "manual-inspections.sqlite3"
GROUPS = ("General", "Cashew", "MetalParts")
CLEAR = "No visible defect"
UNCERTAIN = "Unclear"
DEFECTS = (*root_cause.DEFECTS, CLEAR, UNCERTAIN)
SEVERITIES = ("Minor", "Major", "Critical", "Undetermined")
PENDING = "Awaiting second review"
_APP = 0x46564D48
_SCHEMA = """CREATE TABLE manual_cases (
    id TEXT PRIMARY KEY, version TEXT UNIQUE NOT NULL, saved INTEGER NOT NULL,
    author TEXT, source TEXT NOT NULL, product TEXT NOT NULL,
    width INTEGER NOT NULL, height INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL,
    x2 INTEGER NOT NULL, y2 INTEGER NOT NULL,
    crop_width INTEGER NOT NULL, crop_height INTEGER NOT NULL,
    defect TEXT NOT NULL, severity TEXT NOT NULL, requested INTEGER NOT NULL,
    reviewed INTEGER, reviewer TEXT, second_defect TEXT, second_severity TEXT,
    crop BLOB CHECK(length(crop)<=196608)
) STRICT"""
_FIELDS = """id,version,saved,author,source,product,width,height,x,y,x2,y2,crop_width,crop_height,
defect,severity,requested,reviewed,reviewer,second_defect,second_severity,length(crop)"""


class ManualError(ValueError):
    """Fixed messages only. Raw upload and database details must not reach the UI."""


def _check(ok, message="Manual case unavailable. Refresh and check local storage."):
    if not ok:
        raise ManualError(message)


def _id(key):
    return type(key) is str and bool(re.fullmatch("[0-9a-f]{32}", key))


def _now():
    return time.time_ns() // 1000


@dataclass(frozen=True)
class Observation:
    defect: str
    severity: str

    def validate(self):
        levels = SEVERITIES
        if self.defect == CLEAR:
            levels = ("None",)
        elif self.defect == UNCERTAIN:
            levels = ("Undetermined",)
        _check(
            self.defect in DEFECTS and self.severity in levels,
            "Choose an observation and its severity.",
        )


@dataclass(frozen=True)
class Case:
    key: str
    version: str
    saved: int
    author: str | None
    source: str
    product: str
    frame: tuple[int, int]
    box: tuple[int, int, int, int]
    crop_size: tuple[int, int]
    first: Observation
    requested: bool
    reviewed: int | None
    reviewer: str | None
    second: Observation | None
    has_crop: bool
    production: trace.Link | None = None
    repair: reinspection.Report | None = None
    causes: tuple[root_cause.Revision, ...] = ()

    @property
    def defect_options(self):
        return tuple(
            dict.fromkeys(
                o.defect for o in (self.first, self.second) if o and o.defect in root_cause.DEFECTS
            )
        )

    @property
    def status(self):
        if self.second:
            if UNCERTAIN in (self.first.defect, self.second.defect):
                return "Inconclusive"
            return "Observations match" if self.first == self.second else "Observations differ"
        if self.requested:
            return PENDING if self.has_crop else "Review window closed"
        return "Recorded"


def coordinates(frame, box):
    """Map percentages back to the original pixels using half-open bounds."""
    try:
        _check(type(box) is tuple)
        validate_box(box)
        left, top, right, bottom = (
            round(percent * side / 100) for percent, side in zip(box, frame * 2, strict=True)
        )
        if 0 < right - left < frame[0] and 0 < bottom - top < frame[1]:
            return left, top, right, bottom
    except InvalidCase:
        pass
    raise ManualError("Choose a region spanning 1–75% on each axis and at least one pixel.")


def region(image, box):
    crop = image.crop(coordinates(image.size, box))
    crop.thumbnail((MAX_CROP, MAX_CROP), Image.Resampling.BILINEAR)
    return crop


def _decode(row, now, production=None, repair=None, causes=()):
    (
        key,
        version,
        saved,
        author,
        source,
        product,
        w,
        h,
        x,
        y,
        x2,
        y2,
        cw,
        ch,
        defect,
        severity,
        requested,
        stamp,
        reviewer,
        other,
        level,
        size,
    ) = row
    _check(_id(key) and _id(version) and 0 < saved <= now < saved + ORDINARY)
    _check(source in ("Upload", "Camera") and product in GROUPS)
    _check(0 < w <= uploads.MAX_SIDE and 0 < h <= uploads.MAX_SIDE and w * h <= uploads.MAX_PIXELS)
    box = x, y, x2, y2
    left, top, right, bottom = coordinates((w, h), box)
    _check(0 < cw <= min(right - left, MAX_CROP) and 0 < ch <= min(bottom - top, MAX_CROP))
    # Protected cases reference individually sealed crops by a random 16-byte handle.
    stored_size = 16 if access.attributed_rows() else cw * ch * 3
    _check(size == (stored_size if now < saved + PHOTO else None))
    _check(
        (valid_alias(author) if access.attributed_rows() else author is None)
        and requested in (0, 1)
    )
    _check(not requested or author)
    _check(production is None or production.operator == author)
    first = Observation(defect, severity)
    first.validate()
    second = None
    if stamp is None:
        _check(reviewer is None and other is None and level is None)
    else:
        _check(requested and saved <= stamp <= now and stamp < saved + PHOTO)
        _check(valid_alias(reviewer) and reviewer != author)
        second = Observation(other, level)
        second.validate()
    for revision in causes:
        if revision.finding.defect != first.defect:
            _check(stamp is not None and stamp <= revision.stamp)
    return root_cause.validate_history(
        Case(
            key,
            version,
            saved,
            author,
            source,
            product,
            (w, h),
            box,
            (cw, ch),
            first,
            bool(requested),
            stamp,
            reviewer,
            second,
            size is not None,
            production,
            reinspection.report(repair, production, saved, now, size is not None, (cw, ch), PHOTO),
            causes,
        )
    )


@contextmanager
def _transaction(root, action, key="", *, create=False):
    try:
        with access.storage(
            root, "manual", action, key, create, lambda: owner_database(root, create, FILE)
        ) as (db, new, regions):
            if db is None:
                if regions is not None:
                    regions.verify_index([])
                yield None, 0, None
                return
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA foreign_keys=ON")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 262144)
            db.execute("BEGIN IMMEDIATE")
            if new:
                db.execute(_SCHEMA)
                db.execute(f"PRAGMA application_id={_APP}")
                db.execute("PRAGMA user_version=1")
            _check(db.execute("PRAGMA application_id").fetchone() == (_APP,))
            _check(root_cause.schema_matches(db, "manual", [_SCHEMA]))
            now = _now()
            live = []
            if regions is not None:
                live = db.execute(
                    "SELECT crop,saved FROM manual_cases WHERE crop IS NOT NULL LIMIT ?",
                    (LIMIT + 1,),
                ).fetchall()
                _check(len(live) <= LIMIT)
            reinspection.expire(db, "manual", regions, now - PHOTO, LIMIT, live)
            db.execute("DELETE FROM manual_cases WHERE saved<=?", (now - ORDINARY,))
            db.execute(
                "UPDATE manual_cases SET crop=NULL,version=lower(hex(randomblob(16))) "
                "WHERE crop IS NOT NULL AND saved<=?",
                (now - PHOTO,),
            )
            db.execute("SAVEPOINT action")
            try:
                yield db, now, regions
            except ValueError:
                # A stale review or delete cannot undo a due expiry.
                db.execute("ROLLBACK TO action")
                db.commit()
                raise
    except ManualError:
        raise
    except (OSError, sqlite3.Error, ValueError, TypeError, OverflowError):
        raise ManualError("Manual cases unavailable. Check the private local store.") from None


def expire(root):
    with _transaction(root, "expire"):
        pass


def create(
    root,
    key,
    payload,
    *,
    permitted,
    confirmed,
    source,
    product,
    box,
    observation,
    request_review,
    production=None,
):
    """Validate the original upload again. Never accept caller-supplied pixels or identity."""
    _check(permitted is True and confirmed is True, "Confirm permission to save this region.")
    _check(_id(key) and type(request_review) is bool and type(observation) is Observation)
    _check(source in ("Upload", "Camera") and product in GROUPS)
    observation.validate()
    links = {} if production is None else {trace.SINGLE: production}
    if links:
        try:
            trace.validate(links, (trace.SINGLE,))
        except trace.InvalidTrace as exc:
            raise ManualError("Check the production identity.") from exc
    _check(not request_review or access.actor(), "Second review requires a signed-in station.")
    image = uploads.decode_upload(payload)
    crop = region(image, box)
    with _transaction(root, "record", key, create=True) as (db, now, regions):
        author = access.actor()
        _check(
            not db.execute("SELECT 1 FROM manual_cases WHERE id=?", (key,)).fetchone(),
            "This frame already has a case. Clear it before starting another inspection.",
        )
        _check(
            db.execute("SELECT count(*) FROM manual_cases").fetchone()[0] < LIMIT,
            "Manual case storage is full. Review retained cases in Reports.",
        )
        db.execute(
            """INSERT INTO manual_cases VALUES (
                    ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL,NULL,?)""",
            (
                key,
                uuid4().hex,
                now,
                author,
                source,
                product,
                *image.size,
                *box,
                *crop.size,
                observation.defect,
                observation.severity,
                int(request_review),
                regions.save(crop.tobytes()) if regions is not None else crop.tobytes(),
            ),
        )
        trace.attach(db, "manual", key, links)
    return key


def cases(root):
    with _transaction(root, "view") as (db, now, _):
        if db is None:
            return ()
        rows = db.execute(
            f"SELECT {_FIELDS} FROM manual_cases ORDER BY saved DESC,id LIMIT ?", (LIMIT + 1,)
        ).fetchall()
        _check(len(rows) <= LIMIT)
        links = trace.for_cases(db, LIMIT)
        _check(links.keys() <= {(row[0], trace.SINGLE) for row in rows})
        reports = reinspection.listing(db, LIMIT)
        investigations = root_cause.histories(db, now, LIMIT)
        _check(reports.keys() | investigations.keys() <= {row[0] for row in rows})
        return tuple(
            _decode(
                row,
                now,
                links.get((row[0], trace.SINGLE)),
                reports.get(row[0]),
                investigations.get(row[0], ()),
            )
            for row in rows
        )


def _current(db, now, key, version):
    message = "Manual case changed or expired. Refresh and check your selection."
    _check(db is not None and _id(key) and _id(version), message)
    row = db.execute(
        f"SELECT {_FIELDS} FROM manual_cases WHERE id=? AND version=?", (key, version)
    ).fetchone()
    _check(row, message)
    links = trace.for_parent(db, key)
    _check(set(links) <= {trace.SINGLE})
    return _decode(
        row,
        now,
        links.get(trace.SINGLE),
        reinspection.listing(db, LIMIT).get(key),
        root_cause.histories(db, now, 1, key=key).get(key, ()),
    )


def _stored(db, key):
    return db.execute("SELECT crop FROM manual_cases WHERE id=?", (key,)).fetchone()[0]


def _pixels(db, regions, case):
    _check(case.has_crop, "This region has expired.")
    raw = _stored(db, case.key)
    if regions is not None:
        raw = regions.load(raw)
    _check(len(raw) == case.crop_size[0] * case.crop_size[1] * 3)
    return raw


def load_crop(root, key, version):
    with _transaction(root, "view", key) as (db, now, regions):
        case = _current(db, now, key, version)
        return Image.frombytes("RGB", case.crop_size, _pixels(db, regions, case))


def investigate(root, key, version, finding, *, acknowledged):
    with _transaction(root, root_cause.permission(finding), key) as (db, now, _):
        case = _current(db, now, key, version)
        root_cause.record(db, "manual", case, now, finding, acknowledged=acknowledged)


def reinspect(root, key, version, payload, decision):
    with _transaction(root, "reinspect", key) as (db, now, regions):
        case = _current(db, now, key, version)
        before = Image.frombytes("RGB", case.crop_size, _pixels(db, regions, case))
        reinspection.save(db, regions, "manual", now, case, before, payload, decision)


def load_after(root, key, version):
    with _transaction(root, "view", key) as (db, now, regions):
        case = _current(db, now, key, version)
        _check(case.repair and case.has_crop)
        return reinspection.load(db, regions, key, case.crop_size)


def second_review(root, key, version, observation, *, confirmed):
    _check(
        confirmed is True and type(observation) is Observation, "Confirm the second observation."
    )
    observation.validate()
    with _transaction(root, "second_review", key) as (db, now, regions):
        case = _current(db, now, key, version)
        reviewer = access.actor()
        _check(
            reviewer and reviewer != case.author,
            "A different signed-in supervisor must review this case.",
        )
        _check(case.status == PENDING, "This case is no longer awaiting review.")
        _pixels(db, regions, case)
        db.execute(
            """UPDATE manual_cases SET version=?,reviewed=?,reviewer=?,
                   second_defect=?,second_severity=? WHERE id=?""",
            (uuid4().hex, now, reviewer, observation.defect, observation.severity, key),
        )


def remove(root, key, version, *, confirmed):
    _check(confirmed is True, "Confirm permanent deletion of this manual case.")
    with _transaction(root, "delete", key) as (db, now, regions):
        case = _current(db, now, key, version)
        if regions is not None and case.has_crop:
            regions.discard(_stored(db, key))
        reinspection.discard(db, regions, key)
        db.execute("DELETE FROM manual_cases WHERE id=?", (key,))
