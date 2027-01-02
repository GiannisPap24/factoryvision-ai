"""Indivisible practice groups. Relationships are checked before eligibility."""

from dataclasses import dataclass
from itertools import combinations

from factoryvision.domain import leakage


@dataclass(frozen=True)
class View:
    code: str
    source: int
    plate: int  # Shared physical identity across sources, distinct from a filename
    capture: int | None
    exposure: str
    method: str | None
    independent_reviews: bool = False
    reserved: str | None = None
    derived_from: str | None = None
    resolved: bool = True


def connected(views):
    """Keep transitive links, including an excluded original and its derivatives."""
    codes = tuple(v.code for v in views)
    links = []
    for view in views:
        if not view.code or not view.source or not view.plate:
            raise ValueError("Missing practice identity.")
        if view.derived_from is not None:
            links.append((view.derived_from, view.code, "derivative"))
    for left, right in combinations(views, 2):
        if left.plate == right.plate:
            links.append((left.code, right.code, "plate"))
        if left.capture is not None and left.capture == right.capture:
            links.append((left.code, right.code, "capture"))
    groups = leakage.connected_groups(codes, ((a, b) for a, b, _ in links))
    return groups, tuple(links)


def expand(groups, assignments, allowed):
    """Require one explicit destination per component, including mandatory exclusions."""
    if type(assignments) is not dict or set(assignments) != {g[0] for g in groups}:
        raise ValueError("Incomplete practice assignments.")
    layout = {key: assignments[group[0]] for group in groups for key in group}
    if leakage.audit_layout(groups, layout, allowed):
        raise ValueError("A connected group crosses roles.")
    return layout
