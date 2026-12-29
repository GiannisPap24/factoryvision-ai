"""Descriptive case counts. A production code records context, never a causal inference."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store, root_cause, traceability, visual_store

DEFECTS = "Reported defects"
CONFIRMED = "Confirmed causes"
SUSPECTED = "Suspected causes"
MEASURES = (DEFECTS, CONFIRMED, SUSPECTED)
DIMENSIONS = ("Line", "Shift", "Production lot")


@dataclass(frozen=True)
class Case:
    source: str
    key: str
    version: str
    saved: int
    production: traceability.Trace | None
    defect: str | None
    status: str
    cause: str | None


@dataclass(frozen=True)
class Sample:
    retained: int
    cases: tuple[Case, ...]


def read(root, source="All"):
    """Read live metadata only on request. Never silently omit a failed case store."""
    access.require(root, "operations")
    if source not in ("All", "Manual", "Visual"):
        raise ValueError("Choose a case source.")
    rows = []
    retained = 0
    for name in ("Manual", "Visual"):
        if source not in ("All", name):
            continue
        entries = (
            manual_store.cases(root) if name == "Manual" else visual_store.inventory(root).entries
        )
        retained += len(entries)
        for entry in entries:
            options = entry.defect_options
            if not options:
                continue
            # One manual type is usable before analysis. Never infer a visual type from a flag.
            defect = options[0] if len(options) == 1 else None
            latest = entry.causes[-1].finding if entry.causes else None
            rows.append(
                Case(
                    name,
                    entry.key,
                    entry.version,
                    entry.saved,
                    entry.production.trace if entry.production else None,
                    latest.defect if latest else defect,
                    latest.status if latest else root_cause.UNASSESSED,
                    latest.cause if latest else None,
                )
            )
    return Sample(retained, tuple(sorted(rows, key=lambda r: (-r.saved, r.source, r.key))))


@dataclass(frozen=True)
class Rank:
    label: str
    count: int
    cumulative: int


def category(case, measure):
    if measure == DEFECTS:
        return case.defect
    if measure not in MEASURES:
        raise ValueError("Choose a Pareto measure.")
    status = root_cause.CONFIRMED if measure == CONFIRMED else root_cause.SUSPECTED
    return case.cause if case.status == status else None


def pareto(cases, measure):
    counts = Counter(name for case in cases if (name := category(case, measure)) is not None)
    ranks = []
    running = 0
    for label, count in sorted(counts.items(), key=lambda row: (-row[1], row[0])):
        running += count
        ranks.append(Rank(label, count, running))
    return tuple(ranks)


@dataclass(frozen=True)
class Group:
    label: str
    matches: int
    covered: int
    total: int


def group_name(case, dimension):
    trace = case.production
    if not trace:
        return None
    if dimension == "Production lot":
        return f"{trace.product} / {trace.lot}"
    if dimension == "Line":
        return trace.line
    if dimension == "Shift":
        return trace.shift
    raise ValueError("Choose a production grouping.")


def associations(cases, measure, label, dimension):
    """Include groups with zero matches so their coverage stays visible."""
    groups = defaultdict(list)
    for case in cases:
        key = group_name(case, dimension)
        if key is not None:
            groups[key].append(case)
    rows = []
    for group, items in groups.items():
        matches = sum(category(c, measure) == label for c in items)
        covered = (
            sum(c.defect is not None for c in items)
            if measure == DEFECTS
            else sum(c.status != root_cause.UNASSESSED for c in items)
        )
        rows.append(Group(group, matches, covered, len(items)))
    return tuple(sorted(rows, key=lambda g: (-g.matches, -g.total, g.label)))
