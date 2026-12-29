"""Rigid motion exercise for generated diagrams only, separate from demo reports."""

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

CASES = ("Moves with part", "Stays in frame", "Disappears", "Partial movement")
CHECKS = ("In place", "Hidden", "Displaced")
MARK = (255, 190, 65)
PINS = ((164, 248, 236), (224, 238, 255), (175, 194, 255))
_PIN_XY = ((54, 48), (250, 144), (54, 144))
_MARK_XY = (144, 96)
_PIVOT = (224, 96)


def _transform(point, shift, tilt, drop=0):
    """Ground truth generator. Positive angles are clockwise in screen coordinates."""
    angle = math.radians(tilt)
    c, s = math.cos(angle), math.sin(angle)
    x, y = point[0] - _PIVOT[0], point[1] - _PIVOT[1]
    return (round(_PIVOT[0] + shift + c * x - s * y), round(_PIVOT[1] + drop + s * x + c * y))


def _draw(shift, tilt, mark, check, drop=0, extra=False):
    image = Image.new("RGB", (384, 192), "#101e2b")
    draw = ImageDraw.Draw(image)
    for x in range(0, 384, 24):
        draw.line((x, 0, x, 191), fill="#263844")
    for y in range(0, 192, 24):
        draw.line((0, y, 383, y), fill="#263844")
    plate = []
    for x, y, start in ((44, 52, 180), (260, 52, 270), (260, 140, 0), (44, 140, 90)):
        for degree in range(start, start + 91, 10):
            t = math.radians(degree)
            plate.append(
                _transform((x + 20 * math.cos(t), y + 20 * math.sin(t)), shift, tilt, drop)
            )
    draw.polygon(plate, fill="#196660", outline="#63bfaf", width=3)
    for i, (xy, color) in enumerate(zip(_PIN_XY, PINS, strict=True)):
        x, y = _transform(xy, shift, tilt, drop)
        if i == 2:
            if check == "Hidden":
                continue
            if check == "Displaced":
                x += 10
        draw.circle((x, y), 13, fill="#101e2b")
        draw.circle((x, y), 7, fill=color)
    if mark is not None:
        for center in (mark, (322, 20)) if extra else (mark,):
            draw.circle(center, 12, fill="#101e2b", outline="#fff3cd", width=2)
            draw.circle(center, 6, fill=MARK)
    return np.asarray(image)


def diagram(shift: int, mark_shift: int | None):
    mark = None if mark_shift is None else (_MARK_XY[0] + mark_shift, _MARK_XY[1])
    return _draw(shift, 0, mark, CHECKS[0])


def views(case, shift, *, tilt=0, check=CHECKS[0], drop=0, extra=False):
    if type(shift) is not int or not 0 <= shift <= 80:
        raise ValueError("Keep the generated part inside the frame.")
    if type(tilt) is not int or not -7 <= tilt <= 7 or check not in CHECKS:
        raise ValueError("Unsupported synthetic setup.")
    if type(drop) is not int or abs(drop) > 8 or type(extra) is not bool:
        raise ValueError("Unsupported vertical travel or mark count.")
    moved = _transform(_MARK_XY, shift, tilt, drop)
    between = tuple((a + b) // 2 for a, b in zip(_MARK_XY, moved, strict=True))
    mark = (moved, _MARK_XY, None, between)[CASES.index(case)]
    return diagram(0, 0), _draw(shift, tilt, mark, check, drop, extra)


@lru_cache(maxsize=2)
def _dot(radius):
    size = 2 * radius + 1
    image = Image.new("L", (size, size))
    ImageDraw.Draw(image).circle((radius, radius), radius, fill=1)
    return np.nonzero(np.asarray(image))


def _center(pixels, color):
    # Require the entire generated dot. A clipped or doubled feature is not a pin.
    y, x = np.nonzero(pixels[:, :, 0] == color[0])
    match = np.all(pixels[y, x, :] == color, axis=1)
    y, x = y[match], x[match]
    radius = 6 if color == MARK else 7
    dy, dx = _dot(radius)
    if (
        x.size != dx.size
        or not np.array_equal(x - x.min(), dx)
        or not np.array_equal(y - y.min(), dy)
    ):
        return None
    return np.array([x.min() + radius, y.min() + radius], dtype=float)


@dataclass(frozen=True, slots=True)
class Alignment:
    result: str
    distances: tuple[float, float] | None = None
    degrees: float | None = None
    check_error: float | None = None
    separation: float | None = None
    predicted: tuple[float, float] | None = None
    original: tuple[float, float] | None = None


@dataclass(frozen=True, slots=True)
class Registration:
    """Motion in pixel coordinates estimated only from the two fitting pins."""

    start: tuple[float, float]
    end: tuple[float, float]
    angle: float

    def map_point(self, point, *, inverse=False):
        source, target = (self.end, self.start) if inverse else (self.start, self.end)
        angle = -self.angle if inverse else self.angle
        cos, sin = math.cos(angle), math.sin(angle)
        x, y = point[0] - source[0], point[1] - source[1]
        return (target[0] + cos * x - sin * y, target[1] + sin * x + cos * y)


def register(first, second):
    """Estimate motion from two pins. The third never participates in the fit."""
    a, b, c = (_center(first, color) for color in PINS)
    d, e, f = (_center(second, color) for color in PINS)
    if any(p is None for p in (a, b, c, d, e, f)):
        return None, Alignment("Alignment unavailable")
    u, v = b - a, e - d
    # Pixel-centre rounding of two generated pins can change the span by sqrt(2).
    if abs(math.hypot(*v) - math.hypot(*u)) > 1.5:
        return None, Alignment("Alignment inconclusive")
    angle = math.atan2(u[0] * v[1] - u[1] * v[0], u @ v)
    degrees = math.degrees(angle)
    pose = Registration(tuple((a + b) / 2), tuple((d + e) / 2), angle)
    error = math.dist(pose.map_point(c), f)
    if error > 2:
        return None, Alignment("Alignment inconclusive", None, degrees, error)
    return pose, Alignment("Pins aligned", None, degrees, error)


def assess(first, second):
    pose, fit = register(first, second)
    if pose is None:
        return fit
    degrees, error = fit.degrees, fit.check_error
    before, after = _center(first, MARK), _center(second, MARK)
    if before is None or after is None:
        return Alignment("No single mark to compare", None, degrees, error)
    expected = pose.map_point(before)
    separation = math.dist(expected, before)
    if separation <= 6:
        return Alignment("Alignment inconclusive", None, degrees, error, separation)
    part_error = math.dist(after, expected)
    frame_error = math.dist(after, before)
    # A generated midpoint can shift the distance gap by a pixel diagonal.
    # Its moving endpoint is also rounded independently of the two fitting
    # pins. Allow another 1.5 px for that discrepancy on this plate.
    if abs(part_error - frame_error) <= 3:
        result = "Ambiguous movement"
    elif part_error <= 3:
        result = "Consistent with part motion"
    elif frame_error <= 3:
        result = "Consistent with a fixed frame position"
    else:
        result = "Ambiguous movement"
    return Alignment(
        result, (part_error, frame_error), degrees, error, separation, expected, tuple(before)
    )


def guides(second, estimate):
    """Draw after measurement, leaving the input and the original demo report untouched."""
    if estimate.predicted is None or estimate.original is None:
        raise ValueError("Two distinct predictions are required.")
    image = Image.fromarray(second)
    draw = ImageDraw.Draw(image)
    x, y = map(round, estimate.original)
    a, b = map(round, estimate.predicted)
    for width, ring, square in ((5, "#101e2b", "#101e2b"), (3, "#ffffff", "#66faff")):
        draw.circle((x, y), 21, outline=ring, width=width)
        draw.rectangle((a - 17, b - 17, a + 17, b + 17), outline=square, width=width)
    return np.asarray(image)


def compare(first, second):
    aligned = assess(first, second)
    return aligned.result, aligned.distances


@dataclass(frozen=True, slots=True)
class RegionPair:
    """One generated observation, either counted in both grids or excluded from both."""

    item: str
    travel: int
    frame: int | None = None
    aligned: int | None = None
    exclusion: str = ""


def _cell(point):
    # These synthetic diagrams are exactly divisible into 3 × 3. Reject borderline votes.
    x, y = point
    if not (0 <= x < 384 and 0 <= y < 192):
        return None
    if min(abs(x - 128), abs(x - 256), abs(y - 64), abs(y - 128)) <= 2:
        return None
    return int(y // 64) * 3 + int(x // 128)


def _region_pair(first, second, item, shift):
    pose, fit = register(first, second)
    if pose is None:
        return RegionPair(item, shift, exclusion=fit.result)
    mark = _center(second, MARK)
    if mark is None:
        return RegionPair(item, shift, exclusion="No single mark")
    frame = _cell(mark)
    aligned = _cell(pose.map_point(mark, inverse=True))
    if frame is None or aligned is None:
        return RegionPair(item, shift, exclusion="Uncertain region")
    return RegionPair(item, shift, frame, aligned)


def region_exercise(*, follows_part: bool) -> tuple[RegionPair, ...]:
    """Pair raw and registered votes using generated IDs, never inferred identities."""
    first = diagram(0, None)
    rows = []
    seen = set()
    for item, shift, tilt in (
        ("A", 0, 0),
        ("B", 14, 4),
        ("C", 54, -6),
        ("D", 78, 5),
        ("B", 70, 2),
        ("E", 60, -3),
        ("F", 42, 0),
        ("G", 30, 0),
    ):
        if item in seen:
            rows.append(RegionPair(item, shift, exclusion="Repeat of item " + item))
            continue
        seen.add(item)
        mark = _transform((98, 96), shift, tilt) if follows_part else (158, 96)
        if item == "F":
            mark = None
        second = _draw(shift, tilt, mark, "Displaced" if item == "E" else "In place")
        rows.append(_region_pair(first, second, item, shift))
    return tuple(rows)
