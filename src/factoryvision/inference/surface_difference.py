"""Visual comparison of registered grayscale samples. Never changes inspection evidence."""

from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageColor

from factoryvision.inference.golden_reference import Comparison

# Fixed luma stops for every pair. Small changes remain visible without rescaling each image.
STOPS = (
    (0, "#101933"),
    (8, "#2c4fa6"),
    (24, "#008fb4"),
    (64, "#24c9a1"),
    (128, "#fac64c"),
    (255, "#fff5ab"),
)


@dataclass(frozen=True, eq=False)
class Difference:
    current: np.ndarray = field(repr=False)
    signed: np.ndarray = field(repr=False)

    @property
    def coverage(self):
        return 100 * np.isfinite(self.signed).sum().item() / self.signed.size

    @property
    def median(self):
        return float(np.nanmedian(self.signed))

    def view(self, *, compensate=False):
        correction = self.median if compensate else 0.0
        return View(self.current, np.abs(self.signed - correction), correction)


@dataclass(frozen=True, eq=False)
class View:
    current: np.ndarray = field(repr=False)
    magnitude: np.ndarray = field(repr=False)
    correction: float

    @property
    def mean(self):
        return float(np.nanmean(self.magnitude))

    def peaks(self):
        """Return peak differences in thirds of the current area, excluding unpaired samples."""
        h, w = self.magnitude.shape
        # A sample belongs to the third containing its centre, even for odd grid sizes.
        xs = (round(w / 3), round(2 * w / 3))
        ys = (round(h / 3), round(2 * h / 3))
        return tuple(
            tuple(float(np.nanmax(cell)) for cell in np.split(row, xs, axis=1))
            for row in np.split(self.magnitude, ys, axis=0)
        )

    def render(self, opacity=None):
        """Map only when opacity is None. Unpaired margins always show neutral hatching."""
        values = np.nan_to_num(self.magnitude, nan=0.0)
        levels, colors = zip(*STOPS, strict=True)
        channels = zip(*(ImageColor.getrgb(color) for color in colors), strict=True)
        rgb = np.stack([np.interp(values, levels, channel) for channel in channels], axis=-1)
        if opacity is not None:
            if type(opacity) is not int or not 0 <= opacity <= 100:
                raise ValueError("Invalid overlay opacity.")
            # Fade low differences into the original gray rather than covering the whole part.
            alpha = np.minimum(values / 24, 1.0)[:, :, None] * (opacity / 100)
            rgb = rgb * alpha + self.current[:, :, None] * (1 - alpha)
        missing = np.isnan(self.magnitude)
        if missing.any():
            y, x = np.nonzero(missing)
            rgb[missing] = np.where((x + y) % 8 < 4, 76, 158)[:, None]
        return Image.fromarray(np.rint(rgb).astype(np.uint8))


def build(result: Comparison) -> Difference | None:
    """Compare only the overlap, in current coordinates, using the exact registration grid."""
    first = result.reference.sample
    current = result.current
    if (
        result.grid_shift is None
        or result.warnings
        or first.reading.flags
        or current.reading.flags
        or first.digest == current.digest
        or first.size != current.size
    ):
        return None
    w, h = current.size
    dx, dy = result.grid_shift
    # Match the estimator's strict interior. Each third still has measured samples.
    if abs(dx) >= w // 5 or abs(dy) >= h // 5:
        return None
    left, top = max(0, dx), max(0, dy)
    right, bottom = min(w, w + dx), min(h, h + dy)
    before = np.frombuffer(first.pixels, dtype=np.uint8).reshape(h, w)
    now = np.frombuffer(current.pixels, dtype=np.uint8).reshape(h, w)
    signed = np.full((h, w), np.nan)
    signed[top:bottom, left:right] = np.subtract(
        now[top:bottom, left:right],
        before[top - dy : bottom - dy, left - dx : right - dx],
        dtype=np.int16,
    )
    return Difference(now, signed)
