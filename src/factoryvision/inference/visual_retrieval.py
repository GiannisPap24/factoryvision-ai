"""Fixed-frame, within-method comparison of compact relative maps. No image access."""

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from fractions import Fraction

import numpy as np

from factoryvision.inference import review
from factoryvision.inference import visual_case as case

VERSION = "fv-grid-v1"
TIE = Fraction(2, 100)
WEAK = "Insufficient map contrast or support"
GROUP = "Unknown part or setup"
ALIGNMENT = "Not selected or alignment unverified"
DUPLICATE = "Identical grid across part groups"


@dataclass(frozen=True)
class Profile:
    """Only fields needed for comparison. No review, pin, image or scalar prediction."""

    key: str
    inspection: str
    saved: int
    part: int
    setup: int
    origin: str
    category: str
    source: str
    model: str
    artifact: str
    threshold: float | None
    frame: tuple[int, int]
    map_size: tuple[int, int]
    box: tuple[int, int, int, int]
    ceiling: float

    @classmethod
    def current(cls, e, opened, source, part, setup, box, region):
        """Bind to the original result, before later saves, edits and reruns."""
        case.require(source in ("Upload", "Camera") and e.origin == "research_inference")
        elapsed = review.timestamp_valid(opened) - datetime(1970, 1, 1, tzinfo=UTC)
        return cls(
            "current",
            e.inspection_id,
            elapsed // timedelta(microseconds=1),
            part,
            setup,
            e.origin,
            e.category,
            source,
            e.model_id,
            e.artifact_sha256,
            e.threshold,
            region.frame,
            region.map_size,
            box,
            region.ceiling,
        )

    @classmethod
    def from_entry(cls, entry):
        info = entry.info
        e = info.evidence
        return cls(
            entry.key,
            e.inspection_id,
            entry.saved,
            info.part,
            info.setup,
            e.origin,
            e.category,
            info.source,
            e.model_id,
            e.artifact_sha256,
            e.threshold,
            info.frame,
            info.map_size,
            info.box,
            info.ceiling,
        )


@dataclass(frozen=True)
class Descriptor:
    weights: bytes = field(repr=False)
    version: str = VERSION


@dataclass(frozen=True)
class Hit:
    key: str
    overlap: Fraction


@dataclass(frozen=True)
class Result:
    hits: tuple[Hit, ...]
    excluded: tuple[tuple[str, str], ...]
    issue: str = ""
    alternatives: int = 0


def _invalid(p):
    if any(type(n) is not int or not 1 <= n <= 999999 for n in (p.part, p.setup)):
        return GROUP
    if not all((p.key, p.inspection, p.category, p.model, p.artifact)) or p.saved <= 0:
        return "Incomplete provenance"
    if (p.origin, p.source) != ("generated", "Demo") and not (
        p.origin == "research_inference" and p.source in case.SOURCES
    ):
        return "Unknown source"
    try:
        case.validate_box(p.box)
    except case.InvalidCase:
        return "Invalid region"
    return ""


def _area(box):
    x, y, r, b = box
    return (r - x) * (b - y)


def exclusion(query, other):
    """Metadata preflight only. Intersecting boxes do not establish pose."""
    if issue := _invalid(query) or _invalid(other):
        return issue
    if query.key == other.key or query.inspection == other.inspection:
        return "Same case or inspection"
    if query.part == other.part:
        return "Same physical part"
    if other.saved >= query.saved:
        return "Not saved earlier"
    if query.origin != other.origin or query.source != other.source:
        return "Different source"
    if query.setup != other.setup:
        return "Different capture setup"
    if query.category != other.category:
        return "Different category"
    if (query.model, query.artifact, query.threshold) != (
        other.model,
        other.artifact,
        other.threshold,
    ):
        return "Different model, artifact or frozen threshold"
    if query.frame != other.frame or query.map_size != other.map_size:
        return "Different frame or map dimensions"
    x, y, r, b = query.box
    u, v, s, t = other.box
    intersection = max(0, min(r, s) - max(x, u)) * max(0, min(b, t) - max(y, v))
    if 3 * intersection < _area(query.box) + _area(other.box):
        return "Region overlap below 50%"
    return ""


def describe(p, grid):
    """Retain placement. Ignore background and pixels outside the reviewed rectangle."""
    if type(grid) is not bytes or len(grid) != case.SIDE**2:
        return None
    if not math.isfinite(p.ceiling) or p.ceiling <= 0:
        return None
    a = np.frombuffer(grid, dtype=np.uint8).reshape(case.SIDE, case.SIDE)
    centers = (2 * np.arange(case.SIDE) + 1) * 100
    x, y, r, b = np.searchsorted(centers, np.asarray(p.box) * 2 * case.SIDE)
    roi = a[y:b, x:r]
    if min(roi.shape) < 4:
        return None
    floor = int(np.median(a))
    contrast = int(roi.max()) - floor
    if contrast < 32 or int(np.ptp(roi)) < 32:
        return None
    weights = np.zeros_like(a)
    weights[y:b, x:r] = np.maximum(roi.astype(np.int16) - floor - contrast // 5, 0)
    if np.count_nonzero(weights) < 4:
        return None
    return Descriptor(weights.tobytes())


def similarity(a, b):
    """Exact weighted intersection over union in the same fixed coordinate system."""
    if a.version != VERSION or b.version != VERSION:
        raise ValueError("Incompatible descriptor version.")
    x, y = (np.frombuffer(d.weights, dtype=np.uint8) for d in (a, b))
    return Fraction(int(np.minimum(x, y).sum()), int(np.maximum(x, y).sum()))


def search(query, candidates, grids, *, verified):
    """Only explicitly registered cases can participate. Never fit a shift to an anomaly."""
    if issue := _invalid(query):
        return Result((), (), issue)
    rejected = {}
    eligible = []
    for p in candidates:
        if reason := exclusion(query, p):
            rejected[p.key] = reason
        elif p.key not in verified:
            rejected[p.key] = ALIGNMENT
        else:
            eligible.append(p)
    if not eligible:
        return Result((), tuple(sorted(rejected.items())), "No verified earlier cases.")
    target = describe(query, grids.get(query.key))
    if target is None:
        return Result((), tuple(sorted(rejected.items())), WEAK + " in selected case.")

    # Reject all members of cross-part duplicate sets, even if the regions differ.
    groups = {}
    for p in [query, *eligible]:
        groups.setdefault(grids.get(p.key), set()).add(p.part)
    matches = []
    for p in eligible:
        grid = grids.get(p.key)
        if (d := describe(p, grid)) is None:
            rejected[p.key] = WEAK
        elif len(groups[grid]) > 1:
            rejected[p.key] = DUPLICATE
        elif not (overlap := similarity(target, d)):
            rejected[p.key] = "No shared map support"
        else:
            matches.append((p, overlap))

    # Keep one representative per physical item. Save time only breaks within-item ties.
    hits = []
    seen = set()
    for p, overlap in sorted(matches, key=lambda pair: (-pair[1], -pair[0].saved, pair[0].key)):
        if p.part in seen:
            rejected[p.key] = "Another view of the same earlier part"
            continue
        seen.add(p.part)
        hits.append(Hit(p.key, overlap))
    close = sum(hits[0].overlap - h.overlap <= TIE for h in hits)
    if close > 1:
        hits[:close] = sorted(hits[:close], key=lambda h: h.key)
    return Result(
        tuple(hits), tuple(sorted(rejected.items())), alternatives=close if close > 1 else 0
    )
