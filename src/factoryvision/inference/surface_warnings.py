"""Exploratory review prompts over V1.7 metadata. Never change a case or model decision."""

from collections import defaultdict
from dataclasses import dataclass, replace

from factoryvision.inference import surface_analytics as stats

WINDOW = 5
CLUSTER = 3
RISE = 2
SHARED = 2


@dataclass(frozen=True)
class Evidence:
    rows: tuple[stats.Row, ...]
    lines: tuple[tuple[stats.Row, stats.Mark], ...]
    pending: int

    @property
    def start(self):
        return self.rows[-1].day

    @property
    def end(self):
        return self.rows[0].day

    @property
    def items(self):
        return len({row.key for row, _ in self.lines})

    @property
    def reviewed(self):
        return len({row.key for row, mark in self.lines if mark.verdict == stats.MATCH})


@dataclass(frozen=True)
class Signal:
    lot: str
    cell: str
    defect: str
    recent: Evidence
    previous: Evidence | None
    peers: tuple[str, ...]

    @property
    def cluster(self):
        return self.recent.items >= CLUSTER

    @property
    def increase(self):
        return (
            self.cluster
            and self.previous is not None
            and self.recent.items - self.previous.items >= RISE
        )

    @property
    def rising(self):
        # With a matched-only filter, earlier pending reviews can explain a numeric rise.
        return self.increase and (
            self.recent.items - self.previous.reviewed - self.previous.pending >= RISE
        )


@dataclass(frozen=True)
class Coverage:
    lot: str
    mapped: int
    # Tied timestamps at the latest or previous cutoff make membership ambiguous.
    windows: int

    @property
    def tied(self):
        return self.windows < min(2, self.mapped // WINDOW)


@dataclass(frozen=True)
class Review:
    coverage: tuple[Coverage, ...]
    warnings: tuple[Signal, ...]


def _windows(rows):
    for end in (WINDOW, 2 * WINDOW):
        if len(rows) < end or (len(rows) > end and rows[end - 1].saved == rows[end].saved):
            break
        yield rows[end - WINDOW : end]


def _evidence(rows, pattern, filters):
    possible = replace(filters, matches_only=False)
    lines = []
    pending = 0
    for row in rows:
        matches = [
            mark
            for mark in row.marks
            if (mark.cell, mark.defect) == pattern and possible.accepts(mark)
        ]
        if matches and not any(m.verdict == stats.MATCH for m in matches):
            pending += 1
        lines.extend((row, mark) for mark in matches if filters.accepts(mark))
    return Evidence(tuple(rows), tuple(lines), pending)


def evaluate(sample, scope, filters=stats.ALL, lots=(), *, aligned_selection=None):
    """Use one authorized snapshot. None means unavailable, never a negative result."""
    if type(filters) is not stats.Filters:
        raise ValueError("Check the finding filters.")
    token, rows = stats.selection(sample, scope, lots)
    if not scope.linked or token != aligned_selection:
        return None

    # Start with every selected lot, including those with no eligible first inspections.
    by_lot = {lot: [] for lot in sorted({r.lot for r in rows})}
    for row in rows:
        if row.mapped:
            by_lot[row.lot].append(row)

    coverage = []
    candidates = defaultdict(list)
    for lot, entries in by_lot.items():
        # Form consecutive windows *before* filters. A nonmatch still occupies its place.
        entries.sort(key=lambda r: (-r.saved, r.key))
        windows = list(_windows(entries))
        coverage.append(Coverage(lot, len(entries), len(windows)))
        if not windows:
            continue
        patterns = {(m.cell, m.defect) for r in windows[0] for m in r.marks if filters.accepts(m)}
        for pattern in patterns:
            current = _evidence(windows[0], pattern, filters)
            if current.items >= SHARED:
                previous = _evidence(windows[1], pattern, filters) if len(windows) == 2 else None
                candidates[pattern].append((lot, current, previous))

    warnings = []
    for (cell, defect), occurrences in candidates.items():
        for lot, current, previous in occurrences:
            peers = tuple(other for other, _, _ in occurrences if other != lot)
            signal = Signal(lot, cell, defect, current, previous, peers)
            if signal.cluster or peers:
                warnings.append(signal)
    warnings.sort(key=lambda w: (not w.rising, -w.recent.items, w.cell, w.defect, w.lot))
    return Review(tuple(coverage), tuple(warnings))
