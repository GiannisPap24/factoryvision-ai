"""Cross-lot counts of human-registered compact map peaks. No inference or crop reads."""

from collections import defaultdict
from dataclasses import dataclass, replace

import numpy as np

from factoryvision.inference import inspection_access as access
from factoryvision.inference import visual_store as store
from factoryvision.inference.visual_case import SIDE

CONFLICT = "Conflicting identities"
OTHER = "Different setup"
REPEAT = "Repeated view"
PENDING = "Registration needed"
OUTSIDE = "Peak outside part"
TIE = "Multiple peak cells"
FLAT = "Flat map"
COUNTED = "Counted"
CELLS = tuple(
    f"{row} {column}"
    for row in ("Top", "Middle", "Bottom")
    for column in ("left", "centre", "right")
)


@dataclass(frozen=True)
class Setup:
    product: str
    station: str
    line: str
    view: str
    setup: int
    source: str
    category: str
    model: str
    artifact: str
    frame: tuple[int, int]
    size: tuple[int, int]


@dataclass(frozen=True)
class Review:
    key: str
    lot: str
    serial: str
    part: int
    reason: str
    cell: int | None = None


@dataclass(frozen=True)
class Group:
    lot: str
    rows: tuple[Review, ...]

    @property
    def counts(self):
        return tuple(sum(r.cell == n for r in self.rows) for n in range(9))

    @property
    def usable(self):
        return sum(self.counts)

    @property
    def items(self):
        return len({r.serial for r in self.rows})


def inventory(root):
    access.require(root, "operations")
    return store.inventory(root)


def setup(entry):
    trace = entry.production.trace
    info = entry.info
    evidence = info.evidence
    return Setup(
        trace.product,
        trace.station,
        trace.line,
        trace.view,
        info.setup,
        info.source,
        evidence.category,
        evidence.model_id,
        evidence.artifact_sha256,
        info.frame,
        info.map_size,
    )


def options(entries):
    lots = defaultdict(set)
    for entry in entries:
        if entry.production:
            lots[setup(entry)].add(entry.production.trace.lot)
    return {s: tuple(sorted(values)) for s, values in lots.items() if len(values) >= 2}


def _conflicts(entries):
    # Check all retained links, even outside the selected lots and setup.
    per_item = defaultdict(set)
    per_part = defaultdict(set)
    per_input = defaultdict(set)
    for e in entries:
        if e.production:
            trace = e.production.trace
            item = trace.item
            per_item[item].add(e.info.part)
            per_part[e.info.part].add(item)
            ev = e.info.evidence
            per_input[ev.inspection_id, ev.image_id].add(item)
    bad = {item for item, parts in per_item.items() if len(parts) > 1}
    for groups in (per_part, per_input):
        for items in groups.values():
            if len(items) > 1:
                bad.update(items)
    return bad


def plan(entries, selected, lots):
    if (
        len(lots) != 2
        or lots[0] == lots[1]
        or not set(lots).issubset(options(entries).get(selected, ()))
    ):
        raise ValueError("Choose two distinct lots with a matching setup.")
    bad = _conflicts(entries)
    seen = set()
    rows = []
    for entry in sorted(entries, key=lambda e: (e.saved, e.key)):
        if not entry.production:
            continue
        t = entry.production.trace
        if t.product != selected.product or t.lot not in lots:
            continue
        if t.item in bad:
            reason = CONFLICT
        elif setup(entry) != selected:
            reason = OTHER
        elif t.item in seen:
            reason = REPEAT
        else:
            reason = PENDING
            seen.add(t.item)
        rows.append(Review(entry.key, t.lot, t.serial, entry.info.part, reason))
    return tuple(rows)


def _classify(row, grid, box):
    if (
        type(box) is not tuple
        or len(box) != 4
        or any(type(n) is not int or not 0 <= n <= 100 for n in box)
    ):
        raise ValueError("Check registration coordinates.")
    x, y, r, b = box
    if r - x < 15 or b - y < 15:
        raise ValueError("Mark at least 15% of each axis between landmarks.")
    if type(grid) is not bytes or len(grid) != SIDE * SIDE:
        raise ValueError("Stored map unavailable.")
    data = np.frombuffer(grid, dtype=np.uint8).reshape(SIDE, SIDE)
    if data.min() == data.max():
        return replace(row, reason=FLAT)
    ys, xs = np.where(data == data.max())
    # Map pixel centres into a shared, oriented rectangle between two fixture landmarks.
    # Integer arithmetic keeps boundaries reproducible. Bottom/right edges are exclusive.
    ix = ((2 * xs + 1) * 50 - SIDE * x) * 3 // (SIDE * (r - x))
    iy = ((2 * ys + 1) * 50 - SIDE * y) * 3 // (SIDE * (b - y))
    if ix.min() < 0 or iy.min() < 0 or ix.max() > 2 or iy.max() > 2:
        return replace(row, reason=OUTSIDE)
    cells = iy * 3 + ix
    if cells.min() != cells.max():
        return replace(row, reason=TIE)
    return replace(row, reason=COUNTED, cell=int(cells[0]))


def compare(root, token, selected, lots, registrations, *, independent):
    """One deterministic view per physical group. Never substitute a later, clearer peak."""
    current = inventory(root)
    if current.token != token:
        raise store.StorageError("Cases changed. Refresh and register the selection again.")
    if independent is not True:
        raise ValueError("Confirm independent items and matching orientation.")
    rows = plan(current.entries, selected, lots)
    eligible = {r.key for r in rows if r.reason == PENDING}
    if type(registrations) is not dict or not registrations or not registrations.keys() <= eligible:
        raise ValueError("Check registration against the selected cases.")
    grids = store.load_grids(root, token, tuple(registrations))
    access.require(root, "operations")
    classified = tuple(
        _classify(row, grids[row.key], registrations[row.key]) if row.key in registrations else row
        for row in rows
    )
    return tuple(Group(lot, tuple(r for r in classified if r.lot == lot)) for lot in lots)
