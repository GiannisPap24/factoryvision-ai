"""One optional human-drawn path on the exact RGB crop of a manual plate case."""

from dataclasses import dataclass

from factoryvision.inference import surface_measurement, traceability

MAX_POINTS = 32
VERDICTS = ("Location matches", "Location differs", "Cannot verify location")
INVALID = "Check the line and its position on the selected crop."
TABLE = """CREATE TABLE fv_annotations (
    parent TEXT PRIMARY KEY REFERENCES fv_surface(parent) ON DELETE CASCADE,
    points BLOB NOT NULL CHECK(length(points) BETWEEN 4 AND 64 AND length(points)%2=0),
    verdict TEXT
) STRICT"""


def check_points(points, size, *, draft=False):
    """Integer pixel centres, zero based, in the retained crop only."""
    if type(points) is not tuple or not (0 if draft else 2) <= len(points) <= MAX_POINTS:
        raise ValueError(INVALID)
    for point in points:
        if (
            type(point) is not tuple
            or len(point) != 2
            or not all(
                type(v) is int and 0 <= v < side <= 256 for v, side in zip(point, size, strict=True)
            )
        ):
            raise ValueError(INVALID)
    if len(set(points)) != len(points):
        raise ValueError(INVALID)


@dataclass(frozen=True)
class Annotation:
    points: tuple[tuple[int, int], ...]
    verdict: str | None = None
    scale: surface_measurement.Scale | None = None
    grade: surface_measurement.Grade | None = None

    def validate(self, size, *, reviewed, surface):
        check_points(self.points, size)
        surface_measurement.validate(surface, self.scale, self.grade)
        if reviewed:
            if type(self.verdict) is not str or self.verdict not in VERDICTS:
                raise ValueError("Choose how well the line matches the visible location.")
        elif self.verdict is not None:
            raise ValueError(INVALID)


def enabled(db):
    return traceability.version(db) >= 2000


def attach(db, key, annotation):
    if not enabled(db):
        version = traceability.version(db)
        db.execute(TABLE)
        db.execute(f"PRAGMA user_version={version + 1000}")
    raw = bytes(value for point in annotation.points for value in point)
    db.execute("INSERT INTO fv_annotations VALUES (?,?,NULL)", (key, raw))
    surface_measurement.attach(db, key, annotation.scale, annotation.grade)


def records(db, limit, key=None):
    if not enabled(db):
        return {}
    sql = "SELECT parent,points,verdict FROM fv_annotations"
    cursor = db.execute(
        sql if key is None else sql + " WHERE parent=?", () if key is None else (key,)
    )
    rows = cursor.fetchmany(limit + 1)
    if len(rows) > limit:
        raise ValueError(INVALID)
    details = surface_measurement.records(db, limit, key)
    lines = {
        parent: Annotation(
            tuple(zip(raw[::2], raw[1::2], strict=True)),
            verdict,
            *details.pop(parent, (None, None)),
        )
        for parent, raw, verdict in rows
    }
    if details:
        raise ValueError(INVALID)
    return lines


def expire(db, cutoff):
    if enabled(db):
        db.execute(
            "DELETE FROM fv_annotations WHERE parent IN "
            "(SELECT id FROM manual_cases WHERE saved<=?)",
            (cutoff,),
        )
