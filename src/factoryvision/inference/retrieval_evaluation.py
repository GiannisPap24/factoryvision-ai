"""Held-out retrieval accounting. No files, library access, training or tuning."""

from dataclasses import dataclass, field

from factoryvision.inference import visual_retrieval as vr

PROTOCOL = "fv-study-v1"
DESCRIPTOR = "fv-grid-v1"


@dataclass(frozen=True)
class Item:
    profile: vr.Profile
    capture_group: int
    registered: bool
    grid: bytes = field(repr=False)


@dataclass(frozen=True)
class Outcome:
    query: str
    represented: bool
    returned: int
    ambiguous: bool
    first_relevant: int | None
    reason: str

    @property
    def clear(self):
        return self.returned > 0 and not self.ambiguous


@dataclass(frozen=True)
class Measure:
    name: str
    count: int
    total: int


@dataclass(frozen=True)
class Report:
    gallery_size: int
    outcomes: tuple[Outcome, ...]

    @property
    def measures(self):
        all_rows = self.outcomes
        known = [r for r in all_rows if r.represented]
        absent = [r for r in all_rows if not r.represented]

        def measure(name, rows, predicate):
            return Measure(name, sum(predicate(row) for row in rows), len(rows))

        return (
            measure("Clear first hit", known, lambda r: r.clear and r.first_relevant == 1),
            measure("Hit within three", known, lambda r: r.first_relevant in (1, 2, 3)),
            measure("Coverage", all_rows, lambda r: r.returned > 0),
            measure("Ambiguity", all_rows, lambda r: r.ambiguous),
            measure("Wrong clear leader", known, lambda r: r.clear and r.first_relevant != 1),
            measure("False return", absent, lambda r: r.returned > 0),
            measure("False clear leader", absent, lambda r: r.clear),
        )


def _validate(gallery, queries, labels):
    if not gallery or not queries or vr.VERSION != DESCRIPTOR:
        raise ValueError("Check both partitions and the frozen retrieval version.")
    items = gallery + queries
    profiles = [i.profile for i in items]
    keys = {p.key for p in profiles}
    if set(labels) != keys or any(
        type(v) is not str or not v.strip() or v != v.strip() for v in labels.values()
    ):
        raise ValueError("Supply exactly one resolved class per item.")
    for item in items:
        if (
            type(item.registered) is not bool
            or type(item.capture_group) is not int
            or item.capture_group <= 0
            or type(item.grid) is not bytes
            or len(item.grid) != 4096
        ):
            raise ValueError("Invalid acquisition group, registration flag or grid.")
    if any(
        len(group) != len(items)
        for group in (
            keys,
            {p.part for p in profiles},
            {p.inspection for p in profiles},
            {i.capture_group for i in items},
            {i.grid for i in items},
        )
    ):
        raise ValueError("Repeated identity, physical group, acquisition group or grid.")
    # Each query must belong to this single frozen stratum and follow the entire gallery.
    for q in queries:
        for g in gallery:
            if vr.exclusion(q.profile, g.profile):
                raise ValueError("Incompatible stratum, unknown group or inconsistent chronology.")


def evaluate(gallery, queries, labels):
    """Truth is used for accounting only. Never remove a query for failing retrieval."""
    gallery, queries, labels = tuple(gallery), tuple(queries), dict(labels)
    _validate(gallery, queries, labels)
    profiles = tuple(item.profile for item in gallery)
    gallery_labels = {labels[p.key] for p in profiles}
    verified = {item.profile.key for item in gallery if item.registered}
    grids = {item.profile.key: item.grid for item in gallery}
    outcomes = []
    for item in queries:
        q = item.profile
        result = vr.search(
            q,
            profiles,
            {**grids, q.key: item.grid},
            verified=verified if item.registered else set(),
        )
        truth = labels[q.key]
        first = next(
            (rank for rank, h in enumerate(result.hits, 1) if labels[h.key] == truth), None
        )
        reason = ""
        if not item.registered:
            reason = "Query pose unverified"
        elif not result.hits:
            reason = result.issue or "No comparable shared signal"
        elif result.alternatives:
            reason = "Ambiguous leaders"
        elif first == 1:
            reason = "Correct leader"
        else:
            reason = "Wrong leader"
        outcomes.append(
            Outcome(
                q.key,
                truth in gallery_labels,
                len(result.hits),
                bool(result.alternatives),
                first,
                reason,
            )
        )
    return Report(len(gallery), tuple(outcomes))
