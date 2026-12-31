"""Deterministic, bounded procedural metal specimens for local software exercises only."""

from dataclasses import dataclass
from math import atan2, cos, dist, radians, sin

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from factoryvision.inference import golden_reference as golden
from factoryvision.inference import metal_surface as metal
from factoryvision.inference import surface_annotation, surface_measurement

SIZE = (768, 480)
PLATE = (648, 372)
TEXTURES = ("Matte aluminium", "Brushed steel", "Dark anodised aluminium")
SCENES = (
    "Single scratch",
    "Clean plate",
    "Round dent",
    "Scuffed patch",
    "Three scratches",
    "Mixed marks",
)
# The existing measurement algorithms require a fixed image geometry. This internal
# descriptor is never attached to a case, exported or passed to the upload path.
_FRAME = metal.Setup("Upload", *SIZE)
_KINDS = (("Scratch",), (), ("Dent",), ("Scuff",), ("Scratch",) * 3, ("Scratch", "Dent", "Scuff"))


@dataclass(frozen=True)
class Recipe:
    scene: str = SCENES[0]
    texture: str = TEXTURES[0]
    seed: int = 1
    length: int = 120
    width: int = 4
    angle: int = 30
    light: int = 0
    glare: int = 0
    blur: int = 0
    noise: int = 0
    dx: int = 0
    dy: int = 0

    def validate(self):
        if self.scene not in SCENES or self.texture not in TEXTURES:
            raise ValueError("Unknown lab specimen.")
        for value, low, high in (
            (self.seed, 1, 9999),
            (self.length, 12, 144),
            (self.width, 1, 9),
            (self.angle, 0, 179),
            (self.light, -60, 60),
            (self.glare, 0, 100),
            (self.blur, 0, 5),
            (self.noise, 0, 24),
            (self.dx, -36, 36),
            (self.dy, -36, 36),
        ):
            if type(value) is not int or not low <= value <= high:
                raise ValueError("Invalid lab setting.")


@dataclass(frozen=True)
class Mark:
    kind: str
    center: tuple[int, int]
    # Endpoints describe the generated centre line before optical effects.
    ends: tuple[tuple[int, int], tuple[int, int]] | None = None

    @property
    def crop(self):
        x, y = self.center
        return x - 96, y - 96, x + 96, y + 96

    @property
    def length(self):
        return dist(*self.ends) if self.ends else None


@dataclass(frozen=True)
class Pair:
    reference: Image.Image
    specimen: Image.Image
    marks: tuple[Mark, ...]
    comparison: golden.Comparison


def _marks(recipe):
    kinds = _KINDS[SCENES.index(recipe.scene)]
    centers = ((212, 199), (384, 285), (556, 190)) if len(kinds) > 1 else ((384, 240),)
    rng = np.random.default_rng([recipe.seed, 1])
    for n, kind in enumerate(kinds):
        x, y = centers[n]
        x += recipe.dx + int(rng.integers(-12, 13))
        y += recipe.dy + int(rng.integers(-12, 13))
        ends = None
        if kind == "Scratch":
            theta = radians((recipe.angle + 53 * n) % 180)
            length = recipe.length * (1 - 0.2 * n)
            dx, dy = round(length * cos(theta)), round(length * sin(theta))
            a, b = x - dx // 2, y - dy // 2
            ends = ((a, b), (a + dx, b + dy))
        yield Mark(kind, (x, y), ends)


def _texture(recipe):
    # Fixed directional grain is part of the specimen. Sensor noise is applied later.
    w, h = PLATE
    y, x = np.ogrid[:h, :w]
    rng = np.random.default_rng([recipe.seed, 0])
    grain = rng.standard_normal((h, w), dtype=np.float32)
    streaks = rng.standard_normal((h, 1), dtype=np.float32)
    index = TEXTURES.index(recipe.texture)
    light = (170, 140, 72)[index] + 14 * np.cos(x / 127 + y / 272) - y / 28
    if index == 1:
        brushed = sum(np.roll(grain, k, axis=1) for k in range(12))
        light = light + 38 * np.cos(x / 61) + 3 * brushed
    return (light + 5 * grain + (2, 8, 1)[index] * streaks).astype(np.float32)


def _engrave(field, mark, origin, width):
    # Work in a small patch. All allowed centres keep this patch on the plate.
    x, y = (v - o for v, o in zip(mark.center, origin, strict=True))
    patch = field[y - 86 : y + 87, x - 86 : x + 87]
    v, u = np.ogrid[-86:87, -86:87]
    if mark.ends:
        (x0, y0), (x1, y1) = mark.ends
        theta = atan2(y1 - y0, x1 - x0)
        a = u + mark.center[0] - x0
        b = v + mark.center[1] - y0
        along = a * cos(theta) + b * sin(theta)
        across = b * cos(theta) - a * sin(theta)
        # A recessed groove with a lit lip. Taper only outside the two endpoints.
        weight = np.clip(np.minimum(along + 1, mark.length + 1 - along), 0, 1)
        core = np.clip(width / 2 + 0.5 - np.abs(across), 0, 1)
        lip = np.maximum(0, 1 - np.abs(across - width / 2 - 0.75))
        patch += weight * (76 * lip - 115 * core)
    elif mark.kind == "Dent":
        radius = np.hypot(u, v)
        patch += (u + v) * 4.5 * np.exp(-((radius / 22) ** 2))
        patch -= 24 * np.exp(-(((radius - 27) / 3) ** 2))
    else:
        mask = np.maximum(0, 1 - (u / 60) ** 2 - ((v + u * 0.32) / 24) ** 2)
        patch += mask * (32 * np.sin(v * 1.65 + u * 0.49) - 44 + 17 * np.cos(u * 0.43))


def _frame(field, origin, glare=0):
    w, h = PLATE
    if glare:
        y, x = np.ogrid[:h, :w]
        # The light source is fixed in frame coordinates as the plate moves.
        distance = x + origin[0] - 384 + 0.42 * (y + origin[1] - 240)
        field = field + (2.1 * glare) * np.exp(-((distance / 48) ** 2))
    rgb = np.clip(field[..., None] + np.array([-4, 0, 5], dtype=np.float32), 0, 255)
    plate = Image.fromarray(rgb.astype(np.uint8))
    draw = ImageDraw.Draw(plate)
    draw.rounded_rectangle((1, 1, w - 2, h - 2), 17, outline="#edf2f6", width=3)
    draw.rounded_rectangle((5, 5, w - 6, h - 6), 13, outline="#616e7b", width=2)
    for x in (43, w - 44):
        for y in (43, h - 44):
            for r, fill, offset in (
                (22, "#e2e8ec", 2),
                (21, "#636d76", 0),
                (16, "#293441", 1),
                (12, "#141e29", 2),
            ):
                draw.ellipse((x - r, y - r + offset, x + r, y + r + offset), fill)
    # Asymmetric registration slots and an engraved orientation index.
    for x, length in ((111, 106), (239, 42)):
        draw.rounded_rectangle((x, 30, x + length, 50), 10, fill="#ecf1f3")
        draw.rounded_rectangle(
            (x, 28, x + length, 48), 10, fill="#26313d", outline="#69747e", width=3
        )
    for n in range(9):
        x = w - 118 - n * 9
        draw.line((x, h - 32, x, h - (52 if n % 4 == 0 else 43)), "#495564", width=3)
    mask = Image.new("L", PLATE)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), 18, fill=255)
    frame = Image.new("RGB", SIZE, "#172330")
    frame.paste(plate, origin, mask)
    return frame


def generate(recipe):
    recipe.validate()
    marks = tuple(_marks(recipe))
    origin = (60 + recipe.dx, 54 + recipe.dy)
    field = _texture(recipe)
    reference = _frame(field, (60, 54))
    for mark in marks:
        _engrave(field, mark, origin, recipe.width)
    specimen = _frame(field, origin, recipe.glare)
    if recipe.light:
        specimen = specimen.point(lambda value: value + recipe.light)
    if recipe.blur:
        specimen = specimen.filter(ImageFilter.GaussianBlur(recipe.blur))
    if recipe.noise:
        rng = np.random.default_rng([recipe.seed, 2])
        noise = rng.normal(0, recipe.noise, SIZE[::-1])
        specimen = Image.fromarray(
            np.clip(np.asarray(specimen) + noise[..., None], 0, 255).astype(np.uint8)
        )
    anchor = golden.create(reference, _FRAME, golden.Limits(), permitted=True, confirmed=True)
    return Pair(reference, specimen, marks, golden.compare(anchor, specimen, _FRAME))


def check_trace(mark, points):
    """Compare two crop points against the exact raster endpoints, in either direction."""
    if not mark.ends or len(points) != 2:
        raise ValueError("Select a scratch and both endpoints.")
    size = (192, 192)
    surface_annotation.check_points(points, size)
    trace = surface_measurement.geometry(points, size, mark.crop, _FRAME, None)
    a, b = mark.ends
    error = min(max(dist(trace.start, p), dist(trace.end, q)) for p, q in ((a, b), (b, a)))
    return trace.pixels.length, trace.pixels.length - mark.length, error
