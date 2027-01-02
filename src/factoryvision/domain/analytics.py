"""Counts for a filtered practice ledger. Count shared identifiers once per selection."""

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, fields

from factoryvision.domain import label_harmonization as mapping


@dataclass(frozen=True)
class Entry:
    code: str
    source: int
    plate: int
    group: str
    role: str
    category: str
    label_review: bool
    issue: str | None
    session: str | None
    lot: str | None
    variant: bool | None
    derived_from: str | None = None

    @property
    def unresolved(self):
        return self.issue in ("unknown", "unresolved", "unassigned")


@dataclass(frozen=True)
class Filters:
    source: int | None = None
    role: str | None = None
    session: str | None = None
    lot: str | None = None
    category: str | None = None
    focus: str | None = None


_FOCUS = {
    "unresolved": lambda r: r.unresolved,
    "historical": lambda r: r.issue == "historical",
    "label_review": lambda r: r.label_review,
    "variants": lambda r: r.variant is True,
    "originals": lambda r: r.variant is False,
}
_DIMENSIONS = tuple(f.name for f in fields(Filters) if f.name != "focus")


def options(rows):
    choices = {
        key: sorted({getattr(r, key) for r in rows if getattr(r, key) is not None})
        for key in _DIMENSIONS
    }
    choices["focus"] = [key for key, predicate in _FOCUS.items() if any(map(predicate, rows))]
    return choices


def _select(rows, filters):
    if type(filters) is not Filters:
        raise ValueError("Invalid analytics filters.")
    available = options(rows)
    for key, value in asdict(filters).items():
        if value is not None and (
            type(value) is not (int if key == "source" else str) or value not in available[key]
        ):
            raise ValueError("Unknown analytics selection.")
    return [
        row
        for row in rows
        if all(getattr(filters, k) in (None, getattr(row, k)) for k in _DIMENSIONS)
        and (filters.focus is None or _FOCUS[filters.focus](row))
    ]


def _counts(rows, *, detailed):
    return {
        "views": len(rows),
        "plates": len({r.plate for r in rows}),
        "groups": len({r.group for r in rows}),
        "sessions": len({r.session for r in rows}) if detailed else None,
        "lots": len({r.lot for r in rows}) if detailed else None,
        "unresolved_groups": len({r.group for r in rows if r.unresolved}),
        "historical_groups": (
            len({r.group for r in rows if r.issue == "historical"}) if detailed else None
        ),
        "label_review_views": sum(r.label_review for r in rows),
        "variant_views": sum(r.variant is True for r in rows) if detailed else None,
    }


def _breakdown(rows, key, *, detailed):
    buckets = defaultdict(list)
    for row in rows:
        buckets[getattr(row, key)].append(row)
    return [
        {"value": value, **_counts(items, detailed=detailed)}
        for value, items in sorted(buckets.items())
    ]


def summarize(ledger, filters):
    if not ledger or len({r.code for r in ledger}) != len(ledger):
        raise ValueError("Missing or repeated analytics view.")
    detailed = all(r.session and r.lot and type(r.variant) is bool for r in ledger)
    if not detailed and any(
        (r.session is not None or r.lot is not None or r.variant is not None) for r in ledger
    ):
        raise ValueError("Incomplete analytics context.")
    rows = _select(ledger, filters)
    complete = Counter(r.group for r in ledger)
    visible = Counter(r.group for r in rows)
    sources = _breakdown(rows, "source", detailed=detailed)
    totals = _counts(rows, detailed=detailed)
    plates = defaultdict(set)
    for row in rows:
        plates[row.plate].add(row.source)
    categories = Counter(r.category for r in rows)
    return {
        "filters": asdict(filters),
        "ledger_views": len(ledger),
        "totals": totals,
        "sources": sources,
        "roles": _breakdown(rows, "role", detailed=detailed),
        "categories": [
            {"value": key, "views": categories[key]}
            for key in mapping.CATEGORIES
            if categories[key]
        ],
        "plate_counts_by_source_sum": sum(r["plates"] for r in sources),
        "shared_plates": sorted(k for k, v in plates.items() if len(v) > 1),
        "partial_groups": sorted(k for k, v in visible.items() if complete[k] > v),
        "rows": [asdict(r) for r in rows],
    }
