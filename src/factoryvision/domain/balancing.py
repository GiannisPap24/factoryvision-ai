"""Plate-level sampling arithmetic. No image selection, split assignment or training."""

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from math import fsum, sqrt

from factoryvision.domain import leakage

AXES = ("defect", "source", "finish", "origin")
MODERATE, EQUAL = METHODS = ("moderate", "equal")
RARE_BELOW = 3
DEVELOPMENT, CALIBRATION, EVALUATION = PARTITIONS = ("development", "calibration", "evaluation")
UNASSIGNED = "unassigned"


@dataclass(frozen=True)
class Observation:
    code: str
    plate: str  # Common provenance key, independent of source-local names
    capture: str | None
    partition: str
    source: int
    defect: str | None  # Only an unambiguous single term
    finish: str | None
    origin: str | None


def _group(views, *, unassigned):
    """Never let an arbitrary representative vote for a conflicting group."""
    issues = []
    plates = sorted({v.plate for v in views})
    if unassigned:
        issues.append("unassigned")
    if len(plates) != 1:
        issues.append("linked_plates")
    fields = {}
    for axis in AXES:
        values = {getattr(view, axis) for view in views}
        if None in values:
            issues.append("label_review" if axis == "defect" else f"missing_{axis}")
        if len(values - {None}) > 1:
            issues.append("mixed_defects" if axis == "defect" else "conflicting_metadata")
        fields[axis] = next(iter(values)) if len(values) == 1 else None
    return {
        "partition": views[0].partition,
        "plates": plates,
        "views": [v.code for v in views],
        **fields,
        "issues": list(dict.fromkeys(issues)),
    }


def group_views(views, *, unassigned=False):
    """Check all links before excluding any ambiguous labels or missing metadata."""
    views = tuple(views)
    partitions = (UNASSIGNED,) if unassigned else PARTITIONS
    codes = tuple(v.code for v in views)
    if any(not v.plate or (not unassigned and not v.capture) or not v.code for v in views):
        raise ValueError("Incomplete practice identity.")
    edges = (
        (a.code, b.code)
        for a, b in combinations(views, 2)
        if a.plate == b.plate or (a.capture and a.capture == b.capture)
    )
    groups = leakage.connected_groups(codes, edges)
    lookup = {v.code: v for v in views}
    layout = {v.code: v.partition for v in views}
    if leakage.audit_layout(groups, layout, partitions):
        raise ValueError("Linked practice views cross partitions.")
    result = {key: [] for key in partitions}
    for group in groups:
        result[layout[group[0]]].append(_group([lookup[k] for k in group], unassigned=unassigned))
    return result


def _distribution(rows, axis):
    buckets = {}
    for row in rows:
        buckets.setdefault(row[axis], []).append(row)
    return [
        {
            "value": key,
            "plates": len(items),
            "views": sum(len(row["views"]) for row in items),
            "plate_share": len(items) / len(rows),
            "proposed_share": fsum(row["probability"] for row in items),
            "rare": len(items) < RARE_BELOW,
        }
        for key, items in sorted(buckets.items())
    ]


def development(groups, axis, method):
    """Normalize once across eligible development plates, never across views."""
    if axis not in AXES or method not in METHODS:
        raise ValueError("Unknown sampling choice.")
    groups = tuple(groups)
    if any(row["partition"] != DEVELOPMENT for row in groups):
        raise ValueError("Only development groups can receive weights.")
    plates = [plate for row in groups for plate in row["plates"]]
    if len(set(plates)) != len(plates):
        raise ValueError("Repeated plate group.")
    held = [row for row in groups if row["issues"]]
    eligible = [row for row in groups if not row["issues"]]
    counts = Counter(row[axis] for row in eligible)
    weights = [
        1 / (sqrt(counts[row[axis]]) if method == MODERATE else counts[row[axis]])
        for row in eligible
    ]
    total = fsum(weights)
    weighted = []
    for row, weight in zip(eligible, weights, strict=True):
        probability = weight / total
        weighted.append(
            {
                **row,
                "relative_weight": probability * len(eligible),
                "probability": probability,
                "per_view_probability": probability / len(row["views"]),
            }
        )
    return {
        "eligible_plates": len(weighted),
        "eligible_views": sum(len(row["views"]) for row in weighted),
        "held_groups": len(held),
        "held_views": sum(len(row["views"]) for row in held),
        "weighted": weighted,
        "held": held,
        "distributions": {key: _distribution(weighted, key) for key in AXES},
    }
