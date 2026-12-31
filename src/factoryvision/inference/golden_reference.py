"""Session-local, translation-only comparison of matte plate capture conditions."""

from dataclasses import dataclass, field
from hashlib import sha256
from math import ceil, floor, isfinite

import numpy as np
from PIL import Image

from factoryvision.inference import metal_surface as metal

SIZE = 256
MISMATCH = "Restore the original station setup or remove the reference."
NO_ANCHOR = "Use a larger area with distinct landmarks in both directions."
UNKNOWN = "Position uncertain. Check the framing and use distinct landmarks."
MOVED = "Position limit exceeded. Check the fixture and framing."
LIGHT = "Brightness change above the limit. Check lighting and exposure."
SOFT = "Edge RMS drop above the limit. Check focus, lighting and texture."


def probe_size(setup):
    left, top, right, bottom = setup.bounds()
    width, height = right - left, bottom - top
    scale = min(1, SIZE / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


def sampling(setup):
    """Original pixels per probe pixel and the shared measurable shift range."""
    left, top, right, bottom = setup.bounds()
    w, h = probe_size(setup)
    if min(w, h) < 32:
        raise ValueError(NO_ANCHOR)
    x, y = (right - left) / w, (bottom - top) / h
    low = ceil(max(x, y) * 100) / 100
    high = floor(min((w // 5 - 1) * x, (h // 5 - 1) * y) * 100) / 100
    return x, y, low, high


@dataclass(frozen=True)
class Limits:
    shift: float | None = None
    light: float | None = None
    drop: float | None = None

    def validate(self, setup):
        _, _, low, high = sampling(setup)
        for value, minimum, maximum in (
            (self.shift, low, high),
            (self.light, 0, 255),
            (self.drop, 0, 255),
        ):
            if value is not None and not (
                type(value) in (float, int)
                and minimum <= value <= maximum
                and isfinite(value)
                and round(value, 2) == value
            ):
                raise ValueError("Check the comparison limits. Use up to two decimal places.")


@dataclass(frozen=True)
class Sample:
    reading: metal.Reading
    size: tuple[int, int]
    pixels: bytes = field(repr=False)
    digest: bytes = field(repr=False)

    def preview(self):
        return Image.frombytes("L", self.size, self.pixels)


@dataclass(frozen=True)
class Reference:
    setup: metal.Setup
    limits: Limits
    sample: Sample


@dataclass(frozen=True)
class Comparison:
    reference: Reference
    current: Sample
    grid_shift: tuple[int, int] | None
    warnings: tuple[str, ...]

    @property
    def offset(self):
        return _original_pixels(self.grid_shift, self.reference.setup)


def _original_pixels(shift, setup):
    if shift is None:
        return None
    step_x, step_y, _, _ = sampling(setup)
    dx, dy = shift
    return round(dx * step_x, 12), round(dy * step_y, 12)


def sample(image, setup):
    """Keep full-resolution readings, but only a bounded, metadata-free luma thumbnail."""
    reading = metal.measure(image, setup)
    with image.crop(setup.bounds()) as region, region.convert("L") as gray:
        digest = sha256(gray.tobytes()).digest()
        with gray.resize(probe_size(setup), Image.Resampling.BILINEAR) as thumb:
            return Sample(reading, thumb.size, thumb.tobytes(), digest)


def _overlap_stats(array, x, y):
    """Sum and centered energy over all shared rectangles without wrapping edges."""
    height, width = array.shape
    x0, x1 = np.maximum(0, x), np.minimum(width, width + x)
    y0, y1 = np.maximum(0, y), np.minimum(height, height + y)

    def sums(values):
        s = np.pad(values.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        return s[y1, x1] - s[y1, x0] - s[y0, x1] + s[y0, x0]

    total = sums(array)
    count = (x1 - x0) * (y1 - y0)
    return total / count, total, np.maximum(0, sums(array * array) - total**2 / count)


def _grid_shift(first, second):
    """Find a distinct peak of zero-mean normalized cross-correlation on the overlap."""
    w, h = first.size
    a, b = (
        np.frombuffer(frame.pixels, dtype=np.uint8).reshape(h, w).astype(float)
        for frame in (first, second)
    )
    # Zero padding gives linear correlation even at the image boundary.
    shape = 2 * h, 2 * w
    axes = (0, 1)
    spectrum = np.fft.rfft2(b, shape, axes) * np.fft.rfft2(a, shape, axes).conj()
    products = np.fft.irfft2(spectrum, shape, axes)
    rx, ry = w // 5, h // 5
    y, x = np.ogrid[-ry : ry + 1, -rx : rx + 1]
    mean, _, energy = _overlap_stats(a, -x, -y)
    _, total, other = _overlap_stats(b, x, y)
    norm = np.sqrt(energy * other)
    scores = np.full(norm.shape, -1.0)
    np.divide(products[y, x] - mean * total, norm, out=scores, where=norm > 0)
    row, col = np.unravel_index(scores.argmax(), scores.shape)
    dx, dy = int(col) - rx, int(row) - ry
    peak = scores[row, col]
    # Algorithmic ambiguity guards, independent of the operator's bench limits.
    rivals = (abs(x - dx) > 2) | (abs(y - dy) > 2)
    if abs(dx) == rx or abs(dy) == ry or peak < 0.75 or peak - scores[rivals].max() < 0.015:
        return None
    return dx, dy


def create(image, setup, limits, *, permitted, confirmed):
    if permitted is not True or confirmed is not True:
        raise ValueError("Confirm permission and verify the reference part first.")
    limits.validate(setup)
    baseline = sample(image, setup)
    if baseline.reading.flags:
        raise ValueError("Resolve the image quality warnings before setting a reference.")
    if _grid_shift(baseline, baseline) != (0, 0):
        raise ValueError(NO_ANCHOR)
    return Reference(setup, limits, baseline)


def change(now, before):
    """Discard subtraction noise at inclusive limits on 8-bit measurements."""
    return round(now - before, 12)


def compare(reference, image, setup):
    if setup != reference.setup or image.size != (setup.width, setup.height):
        raise ValueError(MISMATCH)
    current = sample(image, setup)
    baseline = reference.sample
    if current.digest == baseline.digest:
        return Comparison(reference, current, None, ())
    shift = _grid_shift(baseline, current)
    offset = _original_pixels(shift, setup)
    limits = reference.limits
    issues = []
    if offset is None:
        issues.append(UNKNOWN)
    elif limits.shift is not None and max(map(abs, offset)) > limits.shift:
        issues.append(MOVED)
    if (
        limits.light is not None
        and abs(change(current.reading.light, baseline.reading.light)) > limits.light
    ):
        issues.append(LIGHT)
    if (
        limits.drop is not None
        and change(baseline.reading.edge, current.reading.edge) > limits.drop
    ):
        issues.append(SOFT)
    return Comparison(reference, current, shift, tuple(issues))
