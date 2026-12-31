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
from factoryvision.inference import (
    metal_surface,
    reinspection,
    root_cause,
    surface_annotation,
    surface_map,
    surface_workflow,
    uploads,
)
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
    surface: metal_surface.Assessment | None = None
    annotation: surface_annotation.Annotation | None = None
    additional: tuple[surface_map.Finding, ...] = ()
    rules: tuple[surface_workflow.Rule, ...] = ()
    steps: tuple[surface_workflow.Step, ...] = ()

    @property
    def findings(self):
        if self.annotation is None:
            return ()
        return (surface_map.Finding(self.first.defect, self.box, self.annotation), *self.additional)

    @property
    def defect_options(self):
        return tuple(
            dict.fromkeys(
                o.defect for o in (self.first, self.second) if o and o.defect in root_cause.DEFECTS
            )
        )

    @property
    def grade_agrees(self):
        # A suspected scratch carries its provisional grade on the primary trace.
        return bool(
            self.second
            and self.first.defect == self.second.defect == "Scratch"
            and self.annotation
            and self.annotation.grade
            and self.annotation.grade.level == self.second.severity
        )

    @property
    def status(self):
        if self.second:
            if self.grade_agrees:
                return "Reviewer confirms line grade"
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


def can_annotate(surface, first, box):
    """A line has the same finding type as the first named observation."""
    if surface is None or first.defect not in root_cause.DEFECTS:
        return False
    x, y, r, b = surface.setup.roi
    return x <= box[0] < box[2] <= r and y <= box[1] < box[3] <= b


def _decode(
    row,
    now,
    production=None,
    repair=None,
    causes=(),
    surface=None,
    annotation=None,
    mapped=None,
    rules=(),
    steps=(),
):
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
    if surface is not None:
        surface.validate((w, h), source, product, first, box)
        _check(not author or defect == CLEAR or requested)
    second = None
    if stamp is None:
        _check(reviewer is None and other is None and level is None)
    else:
        _check(requested and saved <= stamp <= now and stamp < saved + PHOTO)
        _check(valid_alias(reviewer) and reviewer != author)
        second = Observation(other, level)
        second.validate()
    if annotation is not None:
        _check(size is not None and can_annotate(surface, first, box))
        annotation.validate((cw, ch), reviewed=second is not None, surface=surface)
    additional = ()
    if mapped is not None:
        _check(annotation is not None)
        additional, length = mapped
        primary = surface_map.Finding(first.defect, box, annotation)
        surface_map.validate(
            surface, primary, (cw, ch), additional, root_cause.DEFECTS, reviewed=second is not None
        )
        expected = surface_map.byte_count((w, h), box, additional)
        _check(length == ((16 if access.attributed_rows() else expected) if expected else None))
    for revision in causes:
        if revision.finding.defect != first.defect:
            _check(stamp is not None and stamp <= revision.stamp)
    case = root_cause.validate_history(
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
            surface,
            annotation,
            additional,
            rules if surface else (),
            steps,
        )
    )
    return surface_workflow.validate_history(case, now, PHOTO)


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
                live.extend(surface_map.live(db, LIMIT))
            reinspection.expire(db, "manual", regions, now - PHOTO, LIMIT, live)
            surface_annotation.expire(db, now - PHOTO)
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
    surface=None,
    annotation=None,
    additional=(),
    map_confirmed=False,
    map_scale_verified=False,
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
    if surface is not None:
        _check(type(surface) is metal_surface.Assessment)
        try:
            surface.validate(image.size, source, product, observation, box)
            _check(surface.flags == metal_surface.measure(image, surface.setup).flags)
            _check(not access.actor() or observation.defect == CLEAR or request_review)
        except ValueError:
            raise ManualError("Review the surface setup and observation before saving.") from None
    if annotation is not None:
        _check(
            type(annotation) is surface_annotation.Annotation
            and can_annotate(surface, observation, box),
            surface_annotation.INVALID,
        )
        try:
            annotation.validate(crop.size, reviewed=False, surface=surface)
        except ValueError:
            raise ManualError(surface_annotation.INVALID) from None
    _check(type(additional) is tuple, surface_map.INVALID)
    if additional:
        _check(annotation is not None and map_confirmed is True, surface_map.INVALID)
        _check(annotation.scale is None or map_scale_verified is True, surface_map.INVALID)
        try:
            primary = surface_map.Finding(observation.defect, box, annotation)
            surface_map.validate(
                surface, primary, crop.size, additional, root_cause.DEFECTS, reviewed=False
            )
        except ValueError:
            raise ManualError(surface_map.INVALID) from None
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
        if surface is not None:
            metal_surface.attach(db, trace.version(db), key, surface)
        if annotation is not None:
            surface_annotation.attach(db, key, annotation)
        if additional:
            surface_map.attach(db, key, image, box, additional, regions)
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
        surfaces = metal_surface.records(db, trace.version(db), LIMIT)
        annotations = surface_annotation.records(db, LIMIT)
        maps = surface_map.records(db, annotations, LIMIT)
        rules, steps = surface_workflow.histories(db, now, LIMIT)
        _check(steps.keys() <= surfaces.keys())
        _check(annotations.keys() <= surfaces.keys())
        _check(reports.keys() | investigations.keys() | surfaces.keys() <= {row[0] for row in rows})
        return tuple(
            _decode(
                row,
                now,
                links.get((row[0], trace.SINGLE)),
                reports.get(row[0]),
                investigations.get(row[0], ()),
                surfaces.get(row[0]),
                annotations.get(row[0]),
                maps.get(row[0]),
                rules,
                steps.get(row[0], ()),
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
    annotations = surface_annotation.records(db, 1, key)
    rules, steps = surface_workflow.histories(db, now, 1, key)
    return _decode(
        row,
        now,
        links.get(trace.SINGLE),
        reinspection.listing(db, LIMIT).get(key),
        root_cause.histories(db, now, 1, key=key).get(key, ()),
        metal_surface.records(db, trace.version(db), 1, key).get(key),
        annotations.get(key),
        surface_map.records(db, annotations, 1, key).get(key),
        rules,
        steps.get(key, ()),
    )


def publish_rules(root, key, version, limits, *, confirmed):
    with _transaction(root, "quality_rules", key) as (db, now, _):
        case = _current(db, now, key, version)
        surface_workflow.publish(db, case, now, limits, confirmed)


def decide(root, key, version, decision, *, confirmed, exception_confirmed=False):
    with _transaction(root, "quality_decision", key) as (db, now, regions):
        case = _current(db, now, key, version)
        _check(case.surface and case.has_crop)
        _pixels(db, regions, case)
        if case.additional:
            surface_map.load(db, case, regions)
        surface_workflow.record(db, case, now, decision, confirmed, exception_confirmed)


def surface_download(root, key, version, render):
    """Re-read the exact retained revision before rendering and before delivery."""

    def snapshot(action):
        with _transaction(root, action, key) as (db, now, _):
            case = _current(db, now, key, version)
            _check(case.surface is not None and case.has_crop)
            return case

    def build():
        case = snapshot("view")
        data = render(case)
        _check(snapshot("export") == case)
        return data

    return access.deferred_export(root, key, build)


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


def load_map(root, key, version):
    """Load only the approved regions, pinned to the same live case version."""
    with _transaction(root, "view", key) as (db, now, regions):
        case = _current(db, now, key, version)
        _check(case.additional)
        main = Image.frombytes("RGB", case.crop_size, _pixels(db, regions, case))
        return {case.box: main, **surface_map.load(db, case, regions)}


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


def second_review(root, key, version, observation, *, confirmed, location=None):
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
        if case.annotation is None:
            _check(location is None)
        else:
            if case.additional:
                _check(
                    type(location) is tuple and len(location) == len(case.findings),
                    "Review the location of every mapped finding.",
                )
                surface_map.load(db, case, regions)
                surface_map.review(db, key, case.additional, location[1:])
                location = location[0]
            _check(
                type(location) is str and location in surface_annotation.VERDICTS,
                "Choose how well the line matches the visible location.",
            )
            db.execute("UPDATE fv_annotations SET verdict=? WHERE parent=?", (location, key))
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
            if case.additional and (token := surface_map.payload(db, key)) is not None:
                regions.discard(token)
        reinspection.discard(db, regions, key)
        db.execute("DELETE FROM manual_cases WHERE id=?", (key,))
