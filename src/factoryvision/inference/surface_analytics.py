"""Descriptive spatial counts from live human traces, without reading image payloads."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256

from factoryvision.inference import inspection_access as access
from factoryvision.inference import (
    manual_store,
    metal_surface,
    root_cause,
    surface_annotation,
    surface_map,
    surface_measurement,
)

COLUMNS = "ABCDE"
CELLS = tuple(f"{x}{y}" for y in range(1, 6) for x in COLUMNS)
UNRATED = "Undetermined"
LEVELS = (*surface_measurement.GRADES, UNRATED)
MATCH = surface_annotation.VERDICTS[0]


@dataclass(frozen=True)
class Scope:
    setup: metal_surface.Setup
    product: str | None = None
    line: str | None = None
    station: str | None = None
    view: str | None = None

    @property
    def linked(self):
        return self.product is not None


@dataclass(frozen=True)
class Mark:
    number: int
    cell: str
    defect: str
    level: str
    verdict: str | None


@dataclass(frozen=True)
class Row:
    key: str
    version: str
    saved: int
    lot: str | None
    repeat: bool
    unresolved: bool
    marks: tuple[Mark, ...]
    ambiguous: bool = False

    @property
    def day(self):
        return datetime.fromtimestamp(self.saved // 1_000_000, UTC).date()

    @property
    def mapped(self):
        return not self.ambiguous and not self.repeat and not self.unresolved and bool(self.marks)


@dataclass(frozen=True)
class Sample:
    retained: int
    expired: int
    groups: dict[Scope, tuple[Row, ...]]


def _mark(case, number, finding):
    size = surface_map.size(case.frame, finding.box, case.box, case.crop_size)
    bounds = surface_map.bounds(case.frame, finding.box)
    line = finding.line
    x, y = surface_measurement.measure(line, size, bounds, case.surface).position
    # Snap numerical noise at exact boundaries, e.g. reversed paths at 40%.
    col, row = (min(4, int(round(v, 10) // 20)) for v in (x, y))
    return Mark(
        number,
        CELLS[row * 5 + col],
        finding.defect,
        line.grade.level if line.grade else UNRATED,
        line.verdict,
    )


def read(root):
    """Use one authorized metadata snapshot. The case store enforces the crop deadline."""
    access.require(root, "operations")
    entries = sorted(
        (c for c in manual_store.cases(root) if c.surface), key=lambda c: (c.saved, c.key)
    )
    grouped = defaultdict(list)
    expired = 0
    first = {}
    tied = set()
    for case in entries:
        scope = Scope(case.surface.setup)
        repeat = False
        lot = None
        if case.production:
            t = case.production.trace
            scope = Scope(scope.setup, t.product, t.line, t.station, t.view)
            lot = t.lot
            identity = scope, t.item
            saved, key = first.setdefault(identity, (case.saved, case.key))
            repeat = key != case.key
            if repeat and case.saved == saved:
                tied.add(key)
        if not case.has_crop:
            expired += 1
            continue
        unresolved = case.surface.outcome == metal_surface.UNABLE
        # Select the earliest retained inspection before testing eligibility or any filters.
        marks = (
            ()
            if repeat or unresolved
            else tuple(_mark(case, n, f) for n, f in enumerate(case.findings, 1))
        )
        grouped[scope].append(
            Row(case.key, case.version, case.saved, lot, repeat, unresolved, marks)
        )
    # A random case key must not decide which of two simultaneous first traces votes.
    groups = {
        scope: tuple(
            replace(row, marks=(), ambiguous=True) if row.key in tied else row for row in rows
        )
        for scope, rows in grouped.items()
    }
    return Sample(len(entries), expired, groups)


@dataclass(frozen=True)
class Filters:
    defect: str | None = None
    level: str | None = None
    matches_only: bool = False

    def __post_init__(self):
        if (
            self.defect is not None
            and self.defect not in root_cause.DEFECTS
            or self.level is not None
            and self.level not in LEVELS
            or type(self.matches_only) is not bool
        ):
            raise ValueError("Check the finding filters.")

    def accepts(self, mark):
        return (
            mark.verdict in (None, MATCH)
            and (not self.matches_only or mark.verdict == MATCH)
            and (self.defect is None or self.defect == mark.defect)
            and (self.level is None or self.level == mark.level)
        )


@dataclass(frozen=True)
class Period:
    start: date
    mapped: int
    matching: int
    findings: int


@dataclass(frozen=True)
class Result:
    lot: str | None
    repeats: int
    unresolved: int
    unmarked: int
    mapped: int
    disputed: int
    unreviewed: int
    matches: tuple[tuple[Row, Mark], ...]
    counts: tuple[int, ...]
    weeks: tuple[Period, ...]
    ambiguous: int

    @property
    def matching(self):
        return len({r.key for r, _ in self.matches})

    @property
    def repeated(self):
        if not self.counts:
            return ()
        return tuple(
            sorted(
                (c for c, n in zip(CELLS, self.counts, strict=True) if n >= 2),
                key=lambda c: -self.counts[CELLS.index(c)],
            )
        )

    def breakdown(self, attribute):
        counts = Counter(getattr(m, attribute) for _, m in self.matches)
        return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))


def _summarize(rows, filters, lot, aligned):
    repeats = unresolved = unmarked = mapped = disputed = unreviewed = ambiguous = 0
    matches = []
    weeks = defaultdict(lambda: [0, 0, 0])
    counts = Counter()
    for row in rows:
        if row.ambiguous:
            ambiguous += 1
            continue
        if row.repeat:
            repeats += 1
            continue
        if row.unresolved:
            unresolved += 1
            continue
        if not row.mapped:
            unmarked += 1
            continue
        mapped += 1
        week = weeks[row.day - timedelta(days=row.day.weekday())]
        week[0] += 1
        cells = set()
        for mark in row.marks:
            if mark.verdict not in (None, MATCH):
                disputed += 1
            if not filters.accepts(mark):
                continue
            unreviewed += mark.verdict is None
            matches.append((row, mark))
            cells.add(mark.cell)
            week[2] += 1
        # More than one trace on the same inspected unit in this cell counts once.
        counts.update(cells)
        week[1] += bool(cells)
    return Result(
        lot,
        repeats,
        unresolved,
        unmarked,
        mapped,
        disputed,
        unreviewed,
        tuple(matches),
        tuple(counts[cell] for cell in CELLS) if aligned else (),
        tuple(Period(d, *numbers) for d, numbers in sorted(weeks.items())),
        ambiguous,
    )


ALL = Filters()


def selection(sample, scope, lots=()):
    """Bind the alignment checkbox to these exact live versions, setup and lot choices."""
    if scope not in sample.groups:
        raise ValueError("Check the surface setup.")
    if type(lots) is not tuple or len(lots) > 2 or any(type(v) is not str for v in lots):
        raise ValueError("Check the production lots.")
    available = sample.groups[scope]
    if lots and (
        not scope.linked
        or len(set(lots)) != len(lots)
        or not set(lots) <= {r.lot for r in available}
    ):
        raise ValueError("Check the production lots.")
    rows = tuple(row for row in available if not lots or row.lot in lots)
    token = sha256(
        repr((scope, lots, tuple((r.key, r.version, r.repeat, r.ambiguous) for r in rows))).encode()
    ).hexdigest()
    return token, rows


def analyze(sample, scope, filters=ALL, lots=(), *, aligned_selection=None):
    """No pooling between setups. Empty selection pools only lots inside one scope."""
    if type(filters) is not Filters:
        raise ValueError("Check the surface setup.")
    token, selected = selection(sample, scope, lots)
    aligned = sum(row.mapped for row in selected) <= 1 or token == aligned_selection
    if not lots:
        return (_summarize(selected, filters, None, aligned),)
    return tuple(
        _summarize((r for r in selected if r.lot == lot), filters, lot, aligned) for lot in lots
    )
