"""Planar estimates from a human trace. No learned or automatic severity rules."""

import re
from dataclasses import dataclass
from math import atan2, degrees, fsum, hypot
from typing import NamedTuple

from factoryvision.inference import metal_surface, traceability

GRADES = ("Minor", "Major", "Critical")
BASES = ("Approved work instruction", "Approved comparison sample")
INVALID = "Check the reference spans, verification and human assessment."
TABLE = """CREATE TABLE fv_line_details (
    parent TEXT PRIMARY KEY REFERENCES fv_annotations(parent) ON DELETE CASCADE,
    x_px INTEGER, x_um INTEGER, y_px INTEGER, y_um INTEGER, severity TEXT, basis TEXT,
    CHECK((x_px IS NULL)=(x_um IS NULL) AND (x_px IS NULL)=(y_px IS NULL)
        AND (x_px IS NULL)=(y_um IS NULL) AND (severity IS NULL)=(basis IS NULL)),
    CHECK(x_px IS NOT NULL OR severity IS NOT NULL)
) STRICT"""


def _require(condition):
    if not condition:
        raise ValueError(INVALID)


def micrometres(mm):
    """Keep accepted millimetre inputs exact in the logical backup format."""
    _require(type(mm) is str)
    match = re.fullmatch(r"([0-9]{1,7})(?:[.,]([0-9]{1,3}))?", mm)
    _require(match)
    um = int(match[1]) * 1000 + int((match[2] or "").ljust(3, "0"))
    _require(0 < um <= 1_000_000_000)
    return um


@dataclass(frozen=True)
class Scale:
    """Reference spans along the two original image axes for this capture only."""

    x_px: int
    x_um: int
    y_px: int
    y_um: int
    verified: bool = False

    def factors(self, frame):
        _require(self.verified is True)
        for span, length, side in (
            (self.x_px, self.x_um, frame[0]),
            (self.y_px, self.y_um, frame[1]),
        ):
            _require(type(span) is int and 0 < span < side)
            _require(type(length) is int and 0 < length <= 1_000_000_000)
        return self.x_um / (1000 * self.x_px), self.y_um / (1000 * self.y_px)


@dataclass(frozen=True)
class Grade:
    """A provisional human judgement of this line, separate from the case outcome."""

    level: str
    basis: str
    confirmed: bool = False

    def validate(self):
        _require(self.confirmed is True)
        _require(type(self.level) is str and self.level in GRADES)
        _require(type(self.basis) is str and self.basis in BASES)


def validate(surface, scale, grade):
    if scale is None and grade is None:
        return
    _require(surface.outcome != metal_surface.UNABLE and not surface.flags)
    if scale is not None:
        _require(type(scale) is Scale)
        scale.factors((surface.setup.width, surface.setup.height))
    if grade is not None:
        _require(type(grade) is Grade)
        grade.validate()


class Dimensions(NamedTuple):
    length: float
    chord: float
    angle: float


class Measurement(NamedTuple):
    pixels: Dimensions
    millimetres: Dimensions | None
    start: tuple[float, float]
    end: tuple[float, float]
    position: tuple[float, float]
    edge: bool


def _dimensions(segments, chord, sx=1.0, sy=1.0):
    dx, dy = chord[0] * sx, chord[1] * sy
    return Dimensions(
        fsum(hypot(x * sx, y * sy) for x, y in segments),
        hypot(dx, dy),
        degrees(atan2(dy, dx)) % 180,
    )


def measure(line, size, bounds, surface):
    """Map pixel centres to the original frame, respecting separate thumbnail ratios."""
    line.validate(size, reviewed=line.verdict is not None, surface=surface)
    return geometry(line.points, size, bounds, surface.setup, line.scale)


def geometry(points, size, bounds, setup, scale):
    """Shared geometry for validated crop points, independent of any inspection outcome."""
    left, top, right, bottom = bounds
    x0, y0, x1, y1 = setup.bounds()
    width, height = size
    _require(x0 <= left < right <= x1 and y0 <= top < bottom <= y1)
    _require(0 < width <= right - left and 0 < height <= bottom - top)
    sx, sy = (right - left) / width, (bottom - top) / height
    # Pixel (0,0) is centred at coordinate (0,0). ROI edges lie half a pixel outside.
    path = tuple((left + (x + 0.5) * sx - 0.5, top + (y + 0.5) * sy - 0.5) for x, y in points)
    segments = tuple((b[0] - a[0], b[1] - a[1]) for a, b in zip(path[:-1], path[1:], strict=True))
    # The axis depends only on the endpoints. Summing rounded deltas can turn 0° into 180°.
    chord = (path[-1][0] - path[0][0], path[-1][1] - path[0][1])
    pixels = _dimensions(segments, chord)
    mm = None
    if scale:
        mm = _dimensions(segments, chord, *scale.factors((setup.width, setup.height)))
    # Locate half the traced distance in image space, independent of the unit selection.
    remaining = pixels.length / 2
    for (x, y), (dx, dy) in zip(path[:-1], segments, strict=True):
        length = hypot(dx, dy)
        if remaining <= length:
            x += dx * remaining / length
            y += dy * remaining / length
            break
        remaining -= length
    position = (100 * (x + 0.5 - x0) / (x1 - x0), 100 * (y + 0.5 - y0) / (y1 - y0))
    edge = any(a in (0, width - 1) or b in (0, height - 1) for a, b in points)
    return Measurement(pixels, mm, path[0], path[-1], position, edge)


def enable(db):
    version = traceability.version(db)
    if version < 3000:
        db.execute(TABLE)
        db.execute(f"PRAGMA user_version={version + 1000}")


def attach(db, key, scale, grade):
    if scale is None and grade is None:
        return
    enable(db)
    axes = (scale.x_px, scale.x_um, scale.y_px, scale.y_um) if scale else (None,) * 4
    review = (grade.level, grade.basis) if grade else (None, None)
    db.execute("INSERT INTO fv_line_details VALUES (?,?,?,?,?,?,?)", (key, *axes, *review))


def records(db, limit, key):
    if traceability.version(db) < 3000:
        return {}
    sql = "SELECT parent,x_px,x_um,y_px,y_um,severity,basis FROM fv_line_details"
    rows = db.execute(
        sql if key is None else sql + " WHERE parent=?", () if key is None else (key,)
    ).fetchmany(limit + 1)
    _require(len(rows) <= limit)
    result = {}
    for parent, xp, xm, yp, ym, level, basis in rows:
        # Only confirmed values can be inserted. Reject partial groups even on a damaged store.
        scale = None if (xp, xm, yp, ym) == (None,) * 4 else Scale(xp, xm, yp, ym, verified=True)
        grade = None if level is basis is None else Grade(level, basis, confirmed=True)
        _require(scale is not None or grade is not None)
        result[parent] = (scale, grade)
    return result
