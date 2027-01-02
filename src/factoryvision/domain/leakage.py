"""Transitive isolation for a complete rehearsal, including unresolved visual links."""

from dataclasses import dataclass


@dataclass(frozen=True)
class View:
    code: str
    source: int
    parent: int  # Local to the source
    view: int
    part: int  # Common provenance key, separately established across sources
    face: str
    capture: int
    frame: int


def provenance(a: View, b: View):
    reasons = []
    if a.part == b.part or (a.source, a.parent) == (b.source, b.parent):
        reasons.append("same_part")
        if a.face != b.face:
            reasons.append("opposite_faces")
    if a.capture == b.capture:
        reasons.append("shared_capture")
        if abs(a.frame - b.frame) == 1:
            reasons.append("adjacent_frames")
    return reasons


def connected_groups(codes, edges):
    """Include isolated views. Preserve input order without relying on edge order."""
    graph = {code: set() for code in codes}
    if not graph or len(graph) != len(codes):
        raise ValueError("Missing or repeated view.")
    for left, right in edges:
        if left == right or left not in graph or right not in graph:
            raise ValueError("Invalid link.")
        graph[left].add(right)
        graph[right].add(left)

    order = {code: i for i, code in enumerate(codes)}
    groups = []
    visited = set()
    for code in codes:
        if code in visited:
            continue
        pending = {code}
        members = set()
        while pending:
            current = pending.pop()
            members.add(current)
            pending.update(graph[current] - members)
        visited.update(members)
        groups.append(tuple(sorted(members, key=order.__getitem__)))
    return tuple(groups)


def audit_layout(groups, layout, allowed):
    """A missing assignment must never turn a conflict into an empty result."""
    if (
        type(layout) is not dict
        or not groups
        or set(layout) != {code for group in groups for code in group}
        or any(split not in allowed for split in layout.values())
    ):
        raise ValueError("Incomplete or invalid practice layout.")
    conflicts = []
    for group in groups:
        if len({layout[code] for code in group}) > 1:
            conflicts.append(group)
    return tuple(conflicts)
