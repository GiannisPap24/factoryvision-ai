"""Numbered surface findings. The first finding stays in the original manual case."""

import json
from dataclasses import dataclass, replace

from PIL import Image

from factoryvision.inference import (
    metal_surface,
    surface_annotation,
    surface_measurement,
    traceability,
)
from factoryvision.inference.visual_case import validate_box

MAX_FINDINGS = 5
SIDE = 128
INVALID = "Check all mapped findings, their regions and permissions."
DUPLICATE = "This line is already on the map. Draw a different finding."
COVERAGE = "The selected regions cover too much of the frame. Use smaller crops."
TABLE = """CREATE TABLE fv_surface_maps (
    parent TEXT PRIMARY KEY REFERENCES fv_annotations(parent) ON DELETE CASCADE,
    items BLOB NOT NULL CHECK(length(items) BETWEEN 1 AND 8192),
    crop BLOB CHECK(length(crop) BETWEEN 1 AND 196608)
) STRICT"""


def _require(test, error=INVALID):
    if not test:
        raise ValueError(error)


@dataclass(frozen=True)
class Finding:
    defect: str
    box: tuple[int, int, int, int]
    line: surface_annotation.Annotation


def bounds(frame, box):
    _require(type(box) is tuple)
    validate_box(box)
    left, top, right, bottom = (round(n * d / 100) for n, d in zip(box, frame * 2, strict=True))
    _require(0 < right - left < frame[0] and 0 < bottom - top < frame[1])
    return left, top, right, bottom


def size(frame, box, primary_box, primary_size):
    if box == primary_box:
        return primary_size
    x, y, r, b = bounds(frame, box)
    w, h = r - x, b - y
    ratio = max(w, h, SIDE)
    return max(1, round(w * SIDE / ratio)), max(1, round(h * SIDE / ratio))


def crop(image, box):
    return image.crop(bounds(image.size, box)).resize(
        size(image.size, box, None, None), Image.Resampling.BILINEAR
    )


def regions(primary_box, extras):
    return tuple(dict.fromkeys(f.box for f in extras if f.box != primary_box))


def byte_count(frame, primary_box, extras):
    return sum(
        3 * w * h for w, h in (size(frame, box, None, None) for box in regions(primary_box, extras))
    )


def _corners(points):
    """Drop redundant points on a straight segment, preserving bends and reversals."""
    path = []
    for x, y in points:
        if len(path) >= 2:
            (a, b), (c, d) = path[-2:]
            if (c - a) * (y - d) == (d - b) * (x - c) and (c - a) * (x - c) + (d - b) * (y - d) > 0:
                path.pop()
        path.append((x, y))
    return path


def project(point, rect, dims):
    """Crop pixel centre expressed in full-frame coordinates."""
    x, y = point
    left, top, right, bottom = rect
    w, h = dims
    return (
        (2 * left * w + (2 * x + 1) * (right - left)) / (2 * w),
        (2 * top * h + (2 * y + 1) * (bottom - top)) / (2 * h),
    )


def validate(surface, primary, primary_size, extras, defects, *, reviewed):
    _require(type(extras) is tuple and 1 <= len(extras) < MAX_FINDINGS)
    setup = surface.setup
    frame = (setup.width, setup.height)
    x, y, r, b = setup.roi
    seen = set()
    areas = {}
    for entry in (primary, *extras):
        _require(type(entry) is Finding and type(entry.defect) is str and entry.defect in defects)
        if surface.outcome == metal_surface.NEGATIVE:
            _require(entry.defect != "Scratch")
        if surface.outcome == metal_surface.UNABLE:
            _require(entry.defect == "Scratch")
        left, top, right, bottom = bounds(frame, entry.box)
        _require(
            x <= entry.box[0] and y <= entry.box[1] and r >= entry.box[2] and b >= entry.box[3]
        )
        areas[entry.box] = (right - left) * (bottom - top)
        dims = size(frame, entry.box, primary.box, primary_size)
        _require(min(dims) >= 2 and max(dims) <= min(dims) * 8)
        line = entry.line
        _require(type(line) is surface_annotation.Annotation and line.scale == primary.line.scale)
        line.validate(dims, reviewed=reviewed, surface=surface)
        # Exact pixel centres in the full frame. Also reject a repeated path in reverse.
        path = tuple(project(p, (left, top, right, bottom), dims) for p in _corners(line.points))
        signature = min(path, path[::-1])
        _require(signature not in seen, DUPLICATE)
        seen.add(signature)
    # Count distinct selected rectangles conservatively, even when they overlap.
    _require(sum(areas.values()) * 4 <= frame[0] * frame[1] * 3, COVERAGE)


def _encode(extras):
    def item(f):
        line = f.line
        grade = (line.grade.level, line.grade.basis) if line.grade else None
        return (f.defect, f.box, line.points, grade, line.verdict)

    return json.dumps([item(f) for f in extras], separators=(",", ":")).encode("ascii")


def _decode(raw, scale):
    def item(defect, box, points, grade, verdict):
        judgement = None
        if grade is not None:
            _require(type(grade) is list and len(grade) == 2)
            judgement = surface_measurement.Grade(*grade, confirmed=True)
        _require(type(points) is list and len(points) <= surface_annotation.MAX_POINTS)
        _require(type(box) is list and all(type(p) is list for p in points))
        line = surface_annotation.Annotation(tuple(map(tuple, points)), verdict, scale, judgement)
        return Finding(defect, tuple(box), line)

    try:
        data = json.loads(raw)
        _require(type(data) is list and 1 <= len(data) < MAX_FINDINGS)
        _require(all(type(row) is list and len(row) == 5 for row in data))
        extras = tuple(item(*row) for row in data)
        _require(raw == _encode(extras))
        return extras
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise ValueError(INVALID) from None


def enabled(db):
    return traceability.version(db) >= 4000


def attach(db, key, image, primary_box, extras, vault):
    if not enabled(db):
        surface_measurement.enable(db)
        version = traceability.version(db)
        db.execute(TABLE)
        db.execute(f"PRAGMA user_version={version + 1000}")
    raw = b"".join(crop(image, box).tobytes() for box in regions(primary_box, extras))
    stored = (vault.save(raw) if vault else raw) if raw else None
    db.execute("INSERT INTO fv_surface_maps VALUES (?,?,?)", (key, _encode(extras), stored))


def records(db, annotations, limit, key=None):
    if not enabled(db):
        return {}
    sql = "SELECT parent,items,length(crop) FROM fv_surface_maps"
    rows = db.execute(
        sql if key is None else sql + " WHERE parent=?", () if key is None else (key,)
    ).fetchmany(limit + 1)
    _require(len(rows) <= limit)
    found = {}
    for parent, raw, length in rows:
        _require(parent in annotations)
        found[parent] = (_decode(raw, annotations[parent].scale), length)
    return found


def review(db, key, extras, verdicts):
    _require(type(verdicts) is tuple and len(verdicts) == len(extras))
    _require(all(type(v) is str and v in surface_annotation.VERDICTS for v in verdicts))
    updated = tuple(
        replace(f, line=replace(f.line, verdict=v)) for f, v in zip(extras, verdicts, strict=True)
    )
    db.execute("UPDATE fv_surface_maps SET items=? WHERE parent=?", (_encode(updated), key))


def payload(db, key):
    return db.execute("SELECT crop FROM fv_surface_maps WHERE parent=?", (key,)).fetchone()[0]


def load(db, case, vault):
    boxes = regions(case.box, case.additional)
    if not boxes:
        return {}
    data = payload(db, case.key)
    if vault:
        data = vault.load(data)
    _require(len(data) == byte_count(case.frame, case.box, case.additional))
    pos = 0
    images = {}
    for box in boxes:
        w, h = size(case.frame, box, None, None)
        end = pos + 3 * w * h
        images[box] = Image.frombytes("RGB", (w, h), data[pos:end])
        pos = end
    return images


def live(db, limit):
    if not enabled(db):
        return []
    rows = db.execute(
        "SELECT m.crop,c.saved FROM fv_surface_maps m LEFT JOIN manual_cases c "
        "ON m.parent=c.id WHERE m.crop IS NOT NULL"
    ).fetchmany(limit + 1)
    _require(len(rows) <= limit)
    return rows
