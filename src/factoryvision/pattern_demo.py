"""Practice retrieving similar generated marks. No link to inspections or stored history."""

from dataclasses import dataclass, field
from fractions import Fraction

import numpy as np
from PIL import Image, ImageDraw

SIZE = (96, 64)
SETUP = "plate-v1"
PATTERNS = ("Diagonal trace", "Spot cluster", "Open ring", "Parallel lines", "No mark")
RADIUS = 6


@dataclass(frozen=True, slots=True)
class Example:
    view: str
    item: str
    pattern: str
    mask: bytes = field(repr=False)
    setup: str = SETUP

    def pixels(self):
        return np.frombuffer(self.mask, dtype=np.uint8).reshape(SIZE[::-1]).astype(bool)


@dataclass(frozen=True, slots=True)
class Match:
    example: Example
    dx: int
    dy: int
    shared: int
    union: int
    initial_shared: int

    @property
    def overlap(self):
        return Fraction(self.shared, self.union)

    @property
    def initial_overlap(self):
        return Fraction(self.initial_shared, self.union + self.shared - self.initial_shared)


@dataclass(frozen=True, slots=True)
class Result:
    query: Example
    matches: tuple[Match, ...]
    exclusions: tuple[tuple[Example, str], ...]


def _mark(pattern, dx=0, dy=0, *, variant=False):
    """Fixed geometry with separate shapes for the query and the reference set."""
    image = Image.new("L", SIZE)
    draw = ImageDraw.Draw(image)
    x, y = 48 + dx, 32 + dy
    if pattern == "Diagonal trace":
        draw.line(
            [
                (x - 22, y + 14),
                (x - 4, y + 3),
                (x + 6, y - 2 if variant else y - 5),
                (x + 20, y - 14),
            ],
            fill=1,
            width=5,
            joint="curve",
        )
    elif pattern == "Spot cluster":
        for u, v, r in ((-13, -8, 6), (8, -6, 8), (0, 10, 5), (16, 9, 3)):
            draw.circle((x + u, y + v), r + (1 if variant else 0), fill=1)
    elif pattern == "Open ring":
        draw.arc((x - 18, y - 18, x + 18, y + 18), 35, 302 if variant else 325, fill=1, width=5)
    elif pattern == "Parallel lines":
        for h in (-8, 8):
            draw.line((x - 22, y + h, x + (16 if variant else 22), y + h), fill=1, width=5)
    elif pattern != "No mark":
        raise ValueError("Unknown generated pattern.")
    return image.tobytes()


def _examples(query):
    # The final controls are intentionally ineligible, even if they look similar.
    for view, pattern, (x, y) in zip(
        ("A1", "B1", "C1", "D1"), PATTERNS[:-1], ((-3, 2), (4, 1), (-2, -4), (2, 3)), strict=True
    ):
        yield Example(view, view[0], pattern, _mark(pattern, x, y, variant=True))
    yield Example("A2", "A", PATTERNS[0], _mark(PATTERNS[0], 2, -2, variant=True))
    yield Example("Q2", "Q", query.pattern, _mark(query.pattern, -1, 1))
    yield Example("X1", "X", query.pattern, query.mask)
    yield Example("V1", "V", query.pattern, _mark(query.pattern, 1, 1), setup="plate-v0")
    yield Example("N1", "N", "No mark", _mark("No mark"))


def _shifted(padded, dx, dy):
    # Positive x moves the example right, positive y moves it down.
    x, y = RADIUS - dx, RADIUS - dy
    return padded[y : y + SIZE[1], x : x + SIZE[0]]


def _match(query, example, align):
    pixels = example.pixels()
    padded = np.pad(pixels, RADIUS)
    area = int(query.sum() + pixels.sum())
    initial = best = np.count_nonzero(query & pixels)
    dx = dy = 0
    if align:
        for y in range(-RADIUS, RADIUS + 1):
            for x in range(-RADIUS, RADIUS + 1):
                shared = np.count_nonzero(query & _shifted(padded, x, y))
                if shared > best or (shared == best and x * x + y * y < dx * dx + dy * dy):
                    best, dx, dy = shared, x, y
    # Keep the entire reference area in the denominator, even outside the frame.
    return Match(example, dx, dy, best, area - best, initial)


def search(pattern: str, *, offset: int = 0, align: bool = True) -> Result:
    """Only accept the built-in controls. No file, arbitrary mask or lookup endpoint."""
    if (
        type(pattern) is not str
        or type(offset) is not int
        or abs(offset) > 8
        or type(align) is not bool
    ):
        raise ValueError("Invalid synthetic alignment controls.")
    query = Example("Q1", "Q", pattern, _mark(pattern, offset))
    pixels = query.pixels()
    if not pixels.any():
        return Result(query, (), ())
    matches, exclusions = [], []
    seen = {}
    for example in _examples(query):
        if example.setup != query.setup:
            reason = "Different setup version"
        elif example.item == query.item:
            reason = "Same item as query"
        elif example.mask == query.mask:
            reason = "Copy of query mask"
        elif not any(example.mask):
            reason = "No mark"
        elif example.item in seen:
            reason = f"Repeat of {seen[example.item]}"
        else:
            seen[example.item] = example.view
            matches.append(_match(pixels, example, align))
            continue
        exclusions.append((example, reason))
    matches.sort(key=lambda hit: (-hit.overlap, hit.example.view))
    return Result(query, tuple(matches), tuple(exclusions))


def diagram(query: Example, match: Match):
    """Raw query, raw example, and overlap after applying the selected offset."""
    a, b = query.pixels(), match.example.pixels()
    aligned = _shifted(np.pad(b, RADIUS), match.dx, match.dy)

    def plate():
        canvas = np.full((*a.shape, 3), (18, 32, 48), dtype=np.uint8)
        canvas[::8, :] = (32, 53, 71)
        canvas[:, ::8] = (32, 53, 71)
        return canvas

    left, right, overlay = plate(), plate(), plate()
    left[a] = overlay[a] = (45, 212, 191)
    right[b] = overlay[aligned] = (245, 198, 55)
    overlay[a & aligned] = (255, 255, 255)
    return tuple(
        Image.fromarray(image).resize((384, 256), Image.Resampling.NEAREST)
        for image in (left, right, overlay)
    )
