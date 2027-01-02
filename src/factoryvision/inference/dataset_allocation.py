"""5K.1.7. Rehearse a role lock on a closed set of fictional metadata only."""

import json
from dataclasses import asdict, dataclass
from hashlib import sha256

from factoryvision.domain import allocation
from factoryvision.domain.allocation import View
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_examples

HOLD = "Excluded"
ROLES = (*ds.SPLITS, HOLD)
# These are invented evidence declarations for this exercise alone. The reserved
# calibration group is unused. It cannot be reassigned to improve the draft.
_VIEWS = (
    View("V01", 101, 1, 1, ds.USED, ds.TWO, True),
    View("V02", 101, 1, 2, ds.NEW, ds.TWO, True),
    View("V03", 102, 2, 2, ds.NEW, ds.TWO, True),
    View("V04", 102, 2, 3, ds.NEW, ds.TWO, True),
    View("V05", 101, 3, 4, ds.NEW, ds.ONE, reserved=ds.CAL),
    View("V06", 101, 3, 5, ds.NEW, ds.TWO, True),
    View("V07", 102, 4, 6, ds.NEW, ds.TWO, True),
    View("V08", 102, 4, 7, ds.NEW, ds.TWO, True),
    View("V09", 101, 5, 8, ds.NEW, ds.ONE),
    View("V10", 102, 6, 9, ds.NEW, ds.TWO),  # Agreement without verified independence
    View("V11", 101, 7, 10, ds.NEW, ds.TWO, True),
    View("V12", 102, 7, 11, ds.NEW, ds.TWO, True),
    View("V13", 101, 8, 12, ds.UNKNOWN, ds.TWO, True),
    View("V14", 102, 9, 12, ds.NEW, ds.TWO, True),
    View("V15", 102, 10, 13, ds.TEST, ds.TWO, True),
    View("V16", 101, 10, 14, ds.NEW, ds.TWO, True, derived_from="V15"),
    View("V17", 102, 11, 15, ds.NEW, ds.TWO, True, resolved=False),
)


def example():
    return {"V01": ds.DEV, "V07": ds.EVAL, "V09": ds.CAL, "V10": ds.DEV, "V11": ds.EVAL}


def draft():
    return {**example(), "V01": ds.CAL, "V09": ds.EVAL}


def _rules(members):
    reasons = []
    reservations = {v.reserved for v in members if v.reserved is not None}
    if not reservations.issubset(ds.SPLITS) or len(reservations) > 1:
        raise ValueError("Invalid or conflicting reservations.")
    for view in members:
        if view.exposure not in ds.EXPOSURE or (
            view.method is not None and view.method not in ds.REVIEWS
        ):
            raise ValueError("Invalid practice evidence.")
        if view.exposure == ds.TEST:
            reasons.append("historical")
        if view.exposure == ds.UNKNOWN:
            reasons.append("unknown")
        if not view.capture:
            reasons.append("missing_capture")
        if not view.resolved or view.method is None:
            reasons.append("unresolved")
    if reasons:
        return (), list(dict.fromkeys(reasons))
    if reservations:
        reasons.append("reserved")
    if any(v.exposure == ds.USED for v in members):
        reasons.append("development_only")
    if any(v.method == ds.ONE for v in members):
        reasons.append("single")
    if any(v.method == ds.TWO and v.independent_reviews is not True for v in members):
        reasons.append("independence")
    choices = tuple(
        role
        for role in ds.SPLITS
        if (not reservations or role in reservations)
        and all(ds.eligible_split(v, role) for v in members)
        and (role != ds.EVAL or all(v.independent_reviews is True for v in members))
    )
    if reservations and not choices:
        raise ValueError("Reservation incompatible with evidence.")
    return choices, reasons


def _groups(views):
    groups, links = allocation.connected(views)
    records = {v.code: v for v in views}
    rows = []
    for group in groups:
        members = [records[code] for code in group]
        choices, reasons = _rules(members)
        rows.append(
            {
                "id": group[0],
                "views": list(group),
                "plates": sorted({v.plate for v in members}),
                "choices": list(choices),
                "reasons": reasons,
                "editable": bool(choices) and "reserved" not in reasons,
            }
        )
    return groups, links, rows


def _summary(rows, role):
    selected = [r for r in rows if r["role"] == role]
    return {
        "groups": len(selected),
        "plates": sum(len(r["plates"]) for r in selected),
        "views": sum(len(r["views"]) for r in selected),
    }


def _base(scope):
    return {
        "schema": "fv-practice-allocation-v1",
        "rules_version": "1.0.0",
        "scope": scope,
        "study_admission_allowed": False,
        "training_allowed": False,
        "calibration_allowed": False,
        "evaluation_allowed": False,
        "independence_established": False,
        "split_assignment_allowed": False,
    }


def report(plan):
    """Assess a complete, editable group plan against current rehearsal evidence."""
    groups, links, rows = _groups(_VIEWS)
    if type(plan) is not dict or set(plan) != {r["id"] for r in rows if r["editable"]}:
        raise ValueError("Select exactly the editable practice groups.")
    if any(type(x) is not str or x not in ds.SPLITS for x in plan.values()):
        raise ValueError("Unknown practice role.")
    for row in rows:
        role = plan[row["id"]] if row["editable"] else (row["choices"] or [HOLD])[0]
        row["role"] = role
        row["conflict"] = role != HOLD and role not in row["choices"]
    layout = allocation.expand(groups, {r["id"]: r["role"] for r in rows}, ROLES)
    counts = {role: _summary(rows, role) for role in ROLES}
    missing = [role for role in ds.SPLITS if not counts[role]["groups"]]
    conflicts = [r["id"] for r in rows if r["conflict"]]
    return {
        **_base("fictional_groups"),
        "views": [asdict(v) for v in _VIEWS],
        "links": [dict(left=a, right=b, reason=reason) for a, b, reason in links],
        "groups": rows,
        "layout": layout,
        "counts": counts,
        "missing_roles": missing,
        "conflicts": conflicts,
        "can_lock": not missing and not conflicts,
    }


def imported(samples):
    """Keep the original bulk examples unassigned even if a label is recognizable."""
    dataset_examples.validate_selection(samples)
    views = tuple(View(v.code, v.source, v.parent, None, ds.UNKNOWN, None) for v in samples)
    _, _, rows = _groups(views)
    return {
        **_base("unassigned_practice_views"),
        "selected_views": len(views),
        "groups": rows,
        "can_lock": False,
    }


@dataclass(frozen=True)
class Lock:
    assignments: tuple[tuple[str, str], ...]
    digest: str


def _digest(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return sha256(raw).hexdigest()


def lock(plan):
    data = report(plan)
    if not data["can_lock"]:
        raise ValueError("Resolve conflicts and cover all three roles before locking.")
    return Lock(tuple(sorted(plan.items())), _digest(data))


def locked(snapshot):
    """Rebuild the complete inventory, links and layout before offering the receipt."""
    if type(snapshot) is not Lock or type(snapshot.assignments) is not tuple:
        raise ValueError("Invalid practice lock.")
    plan = dict(snapshot.assignments)
    data = report(plan)
    if (
        not data["can_lock"]
        or tuple(sorted(plan.items())) != snapshot.assignments
        or _digest(data) != snapshot.digest
    ):
        raise ValueError("Practice evidence or assignments changed.")
    return {"status": "practice_locked", "plan_sha256": snapshot.digest, "plan": data}
