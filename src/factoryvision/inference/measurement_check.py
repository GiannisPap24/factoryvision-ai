"""Within-frame endpoint repeatability against independent straight reference marks."""

import json
from dataclasses import asdict, dataclass, replace
from itertools import combinations
from math import hypot
from statistics import fmean, stdev

from factoryvision.inference import manual_store, metal_surface, surface_annotation
from factoryvision.inference import surface_measurement as met

REPEATS = 3
MAX_MARKS = 9
INVALID = "Check the reference, region and measurement sequence."
EDGE = "A point touches the crop edge. Move it inside or restart with a wider crop."


def _require(value):
    if not value:
        raise ValueError(INVALID)


@dataclass(frozen=True)
class Sample:
    length_px: float
    length_mm: float
    axis_deg: float
    mid_x_pct: float
    mid_y_pct: float


@dataclass(frozen=True)
class Summary:
    mean_mm: float
    mean_error_mm: float
    max_abs_error_mm: float
    range_mm: float
    sample_sd_mm: float
    max_midpoint_gap_mm: float


@dataclass(frozen=True)
class Mark:
    box: tuple[int, int, int, int]
    crop_size: tuple[int, int]
    nominal_um: int
    samples: tuple[Sample, ...] = ()


@dataclass(frozen=True)
class Check:
    """One capture and one scale. Only completed triplets can enter the report."""

    setup: metal_surface.Setup
    scale: met.Scale
    marks: tuple[Mark, ...] = ()
    current: Mark | None = None
    discarded: int = 0

    def discard(self):
        _require(self.current is not None)
        return replace(self, current=None, discarded=self.discarded + 1)

    def start(self, box, size, nominal, *, confirmed):
        _require(confirmed is True and self.current is None and len(self.marks) < MAX_MARKS)
        frame = self.setup.width, self.setup.height
        self.scale.factors(frame)
        x, y, r, b = self.setup.roi
        self.setup.bounds()
        left, top, right, bottom = manual_store.coordinates(frame, box)
        _require(x <= box[0] < box[2] <= r and y <= box[1] < box[3] <= b)
        _require(type(size) is tuple and len(size) == 2)
        _require(all(type(n) is int and 3 <= n <= 256 for n in size))
        _require(size[0] <= right - left and size[1] <= bottom - top)
        _require(max(size) >= 4 and max(size) <= 8 * min(size))
        return replace(self, current=Mark(box, size, met.micrometres(nominal)))

    def record(self, points):
        mark = self.current
        _require(mark is not None and len(mark.samples) < REPEATS)
        surface_annotation.check_points(points, mark.crop_size)
        _require(len(points) == 2)
        bounds = manual_store.coordinates((self.setup.width, self.setup.height), mark.box)
        result = met.geometry(points, mark.crop_size, bounds, self.setup, self.scale)
        if result.edge:
            raise ValueError(EDGE)
        mm = result.millimetres
        sample = Sample(result.pixels.chord, mm.chord, mm.angle, *result.position)
        updated = replace(mark, samples=(*mark.samples, sample))
        if len(updated.samples) == REPEATS:
            return replace(self, marks=(*self.marks, updated), current=None)
        return replace(self, current=updated)

    def summary(self, mark):
        _require(mark in self.marks and len(mark.samples) == REPEATS)
        lengths = [s.length_mm for s in mark.samples]
        known = mark.nominal_um / 1000
        left, top, right, bottom = self.setup.bounds()
        x, y = self.scale.factors((self.setup.width, self.setup.height))
        # Equal measured lengths may belong to different locations. Keep that visible.
        gap = max(
            hypot(
                (a.mid_x_pct - b.mid_x_pct) * (right - left) * x / 100,
                (a.mid_y_pct - b.mid_y_pct) * (bottom - top) * y / 100,
            )
            for a, b in combinations(mark.samples, 2)
        )
        return Summary(
            fmean(lengths),
            fmean(value - known for value in lengths),
            max(abs(value - known) for value in lengths),
            max(lengths) - min(lengths),
            stdev(lengths),
            gap,
        )

    def encode(self):
        _require(self.current is None and 1 <= len(self.marks) <= MAX_MARKS)
        self.scale.factors((self.setup.width, self.setup.height))
        report = {
            "format": "factoryvision.measurement-check.v1",
            "scope": (
                "same-frame series, operator-declared references and scale, descriptive only, "
                "distinct physical marks not verified"
            ),
            "discarded_series": self.discarded,
            "frame_px": [self.setup.width, self.setup.height],
            "roi_pct": self.setup.roi,
            "scale": asdict(self.scale),
            "marks": [
                {
                    "number": i,
                    "nominal_um": mark.nominal_um,
                    "crop_pct": mark.box,
                    "crop_px": mark.crop_size,
                    "samples": [asdict(s) for s in mark.samples],
                    "summary": asdict(self.summary(mark)),
                }
                for i, mark in enumerate(self.marks, 1)
            ],
        }
        return json.dumps(report, allow_nan=False, indent=2).encode("ascii")
