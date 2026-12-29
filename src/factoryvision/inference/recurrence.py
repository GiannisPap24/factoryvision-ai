"""Batch-local peak counts in frame coordinates. Never retain raw image arrays."""

import hashlib
import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class FramePeak:
    image_size: tuple[int, int]
    map_size: tuple[int, int]
    pixel_digest: bytes
    cell: int | None
    means: tuple[float, ...] | None = None


def _cells(spatial):
    if spatial.ndim != 2 or min(spatial.shape) < 3 or not np.isfinite(spatial).all():
        return ()
    # Split by pixel centre, keeping both outer thirds symmetric for odd sizes.
    h, w = spatial.shape
    dy, dx = round(h / 3), round(w / 3)
    return tuple(
        cell
        for band in np.split(spatial, (dy, h - dy), axis=0)
        for cell in np.split(band, (dx, w - dx), axis=1)
    )


def _peak(cells):
    if not cells:
        return None
    maxima = [cell.max() for cell in cells]
    peak = max(maxima)
    return maxima.index(peak) if maxima.count(peak) == 1 else None


def peak_cell(spatial: np.ndarray) -> int | None:
    """Return one of nine row-major cells only when all maxima share a cell."""
    return _peak(_cells(spatial))


def summarize_frame(original: np.ndarray, spatial: np.ndarray) -> FramePeak:
    cells = _cells(spatial)
    means = None
    if cells and spatial.min() >= 0:
        with np.errstate(over="ignore", invalid="ignore"):
            values = tuple(float(c.mean(dtype=np.float64)) for c in cells)
        if all(math.isfinite(x) for x in values):
            means = values
    return FramePeak(
        original.shape[1::-1],
        spatial.shape[::-1],
        hashlib.sha256(np.ascontiguousarray(original)).digest(),
        _peak(cells),
        means,
    )


@dataclass(frozen=True, slots=True)
class FrameVote:
    """A counted cell, an ambiguous map, or the index of the first matching frame."""

    cell: int | None
    duplicate_of: int | None = None


@dataclass(frozen=True, slots=True)
class Recurrence:
    counts: tuple[int, ...]
    votes: tuple[FrameVote, ...]

    @property
    def duplicates(self):
        return sum(v.duplicate_of is not None for v in self.votes)

    @property
    def ambiguous(self):
        return sum(v.cell is None and v.duplicate_of is None for v in self.votes)

    @property
    def repeated_leaders(self):
        maximum = max(self.counts)
        return tuple(i for i, n in enumerate(self.counts) if n == maximum and n >= 2)


def count_regions(frames: list[FramePeak]) -> Recurrence:
    """Group selection belongs to the validated report. Reject mixed input geometry."""
    if len({(frame.image_size, frame.map_size) for frame in frames}) > 1:
        raise ValueError("Select frames with matching image and map dimensions.")
    counts = [0] * 9
    votes = []
    first = {}
    for i, frame in enumerate(frames):
        if frame.pixel_digest in first:
            votes.append(FrameVote(None, first[frame.pixel_digest]))
            continue
        first[frame.pixel_digest] = i
        if frame.cell is not None:
            if type(frame.cell) is not int or not 0 <= frame.cell < len(counts):
                raise ValueError("Invalid frame region.")
            counts[frame.cell] += 1
        votes.append(FrameVote(frame.cell))
    return Recurrence(tuple(counts), tuple(votes))


@dataclass(frozen=True, slots=True)
class IntensitySummary:
    indices: tuple[int, ...]
    duplicates: int
    missing: int
    means: tuple[float, ...]


def regional_intensity(frames):
    """One equally weighted contribution per distinct frame, including flat responses."""
    votes = count_regions(frames)
    retained = []
    for i, vote in enumerate(votes.votes):
        if vote.duplicate_of is not None:
            continue
        values = frames[i].means
        if (
            values is not None
            and len(values) == 9
            and all(type(x) in (float, int) and math.isfinite(x) and x >= 0 for x in values)
        ):
            retained.append(i)
    n = len(retained)
    means = ()
    if n >= 2:
        means = tuple(math.fsum(frames[i].means[cell] / n for i in retained) for cell in range(9))
    return IntensitySummary(
        tuple(retained), votes.duplicates, len(frames) - votes.duplicates - n, means
    )
