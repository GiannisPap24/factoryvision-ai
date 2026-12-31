"""Manual matte aluminium setup. No classifier, calibration or product disposition."""

import json
from dataclasses import asdict, dataclass
from math import isfinite

from factoryvision.inference import uploads
from factoryvision.inference.input_quality import measure_input

PROFILE = "Matte aluminium · flat plate"
FORMAT = "factoryvision.matte-aluminium.v1"
UNABLE = "Unable to assess"
SUSPECT = "Suspected scratch"
NEGATIVE = "No visible scratch"
OUTCOMES = (UNABLE, SUSPECT, NEGATIVE)
FLAT = "No measurable detail. Check focus and exposure."
LOW = "Too dark for this setup. Check illumination."
HIGH = "Too bright for this setup. Check exposure."
SOFT = "Edge contrast below the limit. Check focus and surface texture."
GLARE = "Bright area above the limit. Check the light angle for glare."
ISSUES = (FLAT, LOW, HIGH, SOFT, GLARE)
INVALID = "Invalid station setup. Check the region, settings and file version."
MAX_BYTES = 2048
TABLE = """CREATE TABLE fv_surface (
    parent TEXT PRIMARY KEY REFERENCES manual_cases(id) ON DELETE CASCADE,
    setup BLOB NOT NULL CHECK(length(setup)<=2048), outcome TEXT NOT NULL, flags INTEGER NOT NULL
) STRICT"""


def _check(condition):
    if not condition:
        raise ValueError(INVALID)


def _pairs(items):
    result = dict(items)
    _check(len(items) == len(result))
    return result


@dataclass(frozen=True)
class Setup:
    source: str
    width: int
    height: int
    roi: tuple[int, int, int, int] = (0, 0, 100, 100)
    angle: int | None = None
    min_light: float | None = None
    max_light: float | None = None
    min_edge: float | None = None
    max_bright: float | None = None

    def bounds(self):
        _check(self.source in ("Upload", "Camera"))
        size = self.width, self.height
        _check(all(type(n) is int and 1 <= n <= uploads.MAX_SIDE for n in size))
        _check(self.width * self.height <= uploads.MAX_PIXELS)
        _check(self.angle is None or type(self.angle) is int and 0 <= self.angle <= 90)
        _check(type(self.roi) is tuple and len(self.roi) == 4)
        _check(all(type(p) is int and 0 <= p <= 100 for p in self.roi))
        left, top, right, bottom = (
            round(p * dimension / 100) for p, dimension in zip(self.roi, size * 2, strict=True)
        )
        _check(right - left >= 2 and bottom - top >= 2)
        for value, maximum in (
            (self.min_light, 255),
            (self.max_light, 255),
            (self.min_edge, 255),
            (self.max_bright, 100),
        ):
            if value is not None:
                _check(type(value) in (float, int) and 0 <= value <= maximum and isfinite(value))
                _check(round(value, 2) == value)
        if self.min_light is not None and self.max_light is not None:
            _check(self.min_light < self.max_light)
        return left, top, right, bottom

    def encode(self):
        self.bounds()
        return json.dumps({"format": FORMAT, **asdict(self)}, sort_keys=True).encode("ascii")


def load(payload):
    """Admit only a complete bounded numeric profile. Never interpret filenames or paths."""
    _check(type(payload) is bytes and 0 < len(payload) <= MAX_BYTES)
    try:
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_pairs)
        _check(type(data) is dict and data.pop("format", None) == FORMAT)
        _check(set(data) == set(Setup.__dataclass_fields__) and type(data["roi"]) is list)
        data["roi"] = tuple(data["roi"])
        profile = Setup(**data)
        profile.bounds()
        return profile
    except (ValueError, RecursionError, TypeError, OverflowError):
        raise ValueError(INVALID) from None


@dataclass(frozen=True)
class Reading:
    light: float
    edge: float
    bright: float
    flags: tuple[str, ...]


def measure(image, setup):
    """Bright-area coverage is a reflection warning proxy, never proof of glare."""
    bounds = setup.bounds()
    _check(image.size == (setup.width, setup.height))
    with image.crop(bounds) as region:
        values = measure_input(region, sharpness=True)
        with region.convert("L") as luma:
            bright = 100 * sum(luma.histogram()[250:]) / values["pixels"]
    light = values["luma_mean"]
    edge = values["edge_contrast_rms"]
    flags = []
    if not edge:
        flags.append(FLAT)
    if setup.min_light is not None and light < setup.min_light:
        flags.append(LOW)
    if setup.max_light is not None and light > setup.max_light:
        flags.append(HIGH)
    if setup.min_edge is not None and edge < setup.min_edge:
        flags.append(SOFT)
    if setup.max_bright is not None and bright > setup.max_bright:
        flags.append(GLARE)
    return Reading(light, edge, bright, tuple(flags))


@dataclass(frozen=True)
class Assessment:
    setup: Setup
    outcome: str
    flags: tuple[str, ...] = ()

    def validate(self, frame, source, product, first, box):
        _check(type(self.setup) is Setup)
        self.setup.bounds()
        _check(product == "MetalParts" and source == self.setup.source)
        _check(frame == (self.setup.width, self.setup.height))
        _check(self.outcome in OUTCOMES)
        _check(
            type(self.flags) is tuple and self.flags == tuple(f for f in ISSUES if f in self.flags)
        )
        _check(not self.flags or self.outcome == UNABLE)
        if self.outcome == NEGATIVE:
            _check(first.defect not in ("Unclear", "Scratch"))
        else:
            _check(first.severity == "Undetermined")
            _check(
                first.defect == "Scratch" or self.outcome == UNABLE and first.defect == "Unclear"
            )
        if first.defect == "Scratch":
            x, y, r, b = self.setup.roi
            _check(x <= box[0] < box[2] <= r and y <= box[1] < box[3] <= b)


def attach(db, version, key, assessment):
    if version < 1000:
        db.execute(TABLE)
        db.execute(f"PRAGMA user_version={version + 1000}")
    mask = sum(1 << ISSUES.index(flag) for flag in assessment.flags)
    db.execute(
        "INSERT INTO fv_surface VALUES (?,?,?,?)",
        (key, assessment.setup.encode(), assessment.outcome, mask),
    )


def records(db, version, limit, key=None):
    if version < 1000:
        return {}
    sql = "SELECT parent, setup, outcome, flags FROM fv_surface"
    rows = db.execute(
        sql if key is None else sql + " WHERE parent=?", () if key is None else (key,)
    ).fetchmany(limit + 1)
    _check(len(rows) <= limit)
    results = {}
    for parent, raw, outcome, mask in rows:
        setup = load(raw)
        _check(raw == setup.encode() and 0 <= mask < 1 << len(ISSUES))
        flags = tuple(flag for i, flag in enumerate(ISSUES) if mask & (1 << i))
        results[parent] = Assessment(setup, outcome, flags)
    return results
