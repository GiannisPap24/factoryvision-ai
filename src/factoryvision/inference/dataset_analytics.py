"""5K.1.8. Join the fictional allocation or a confirmed generated import, never both."""

from dataclasses import dataclass

from factoryvision.domain import analytics
from factoryvision.domain import label_harmonization as mapping
from factoryvision.inference import dataset_allocation as allocation
from factoryvision.inference import dataset_labels

# A separate fictional log supplies session, lot and source annotation evidence.
# These supplemental fields are not covered by the allocation's digest.
# Each value is scoped to the exact view ID, source and physical plate.
_LOG = {
    "V01": (101, 1, "S01", "L01", "SC", "Surface scratch"),
    "V02": (101, 1, "S01", "L01", "SC", "Surface scratch"),
    "V03": (102, 2, "S01", "L01", "D1", "Impact dent"),
    "V04": (102, 2, "S01", "L01", "D1", "Impact dent"),
    "V05": (101, 3, "S02", "L02", "SC", "Surface scratch"),
    "V06": (101, 3, "S02", "L02", "SC", "Surface scratch"),
    "V07": (102, 4, "S03", "L03", "LN", "Scratch line"),
    "V08": (102, 4, "S03", "L03", "LN", "Scratch line"),
    "V09": (101, 5, "S02", "L02", "DT", "Dent"),
    "V10": (102, 6, "S04", "L01", "SC", "Surface contamination"),
    "V11": (101, 7, "S05", "L03", "WS", "Water stain"),
    "V12": (102, 7, "S05", "L03", "SC", "Surface contamination"),
    "V13": (101, 8, "S06", "L04", "SC", "Surface scratch"),
    "V14": (102, 9, "S06", "L04", "B2", "Raised bump"),
    "V15": (102, 10, "S07", "L05", "LN", "Scratch line"),
    "V16": (101, 10, "S07", "L05", "SC", "Surface scratch"),
    "V17": (102, 11, "S06", "L04", "DF", "Defect"),
}


@dataclass(frozen=True)
class Ledger:
    scope: str
    rows: tuple[analytics.Entry, ...]
    plan_sha256: str | None = None

    def report(self, filters=None):
        if filters is None:
            filters = analytics.Filters()
        summary = analytics.summarize(self.rows, filters)
        summary["roles"].sort(key=lambda row: (*allocation.ROLES, "Unassigned").index(row["value"]))
        return {
            "schema": "fv-practice-analytics-v1",
            "scope": self.scope,
            "allocation_sha256": self.plan_sha256,
            "context_revision": None if self.scope == "unassigned_practice_views" else "1.0.0",
            "mapping_version": mapping.VERSION,
            **summary,
            "study_admission_allowed": False,
            "training_allowed": False,
            "calibration_allowed": False,
            "evaluation_allowed": False,
            "split_assignment_allowed": False,
            "independence_established": False,
        }


def _context(plan):
    views = {v["code"]: v for v in plan["views"]}
    if views.keys() != _LOG.keys():
        raise ValueError("Incomplete practice context.")
    rows = []
    lots = {}
    captures = {}
    for group in plan["groups"]:
        issue = None
        if group["role"] == allocation.HOLD:
            issue = next(
                reason
                for reason in ("historical", "unknown", "unresolved")
                if reason in group["reasons"]
            )
        for code in group["views"]:
            view = views[code]
            source, plate, session, lot, term, text = _LOG[code]
            parent = view["derived_from"]
            if (
                (source, plate) != (view["source"], view["plate"])
                or lots.setdefault(plate, lot) != lot
                or captures.setdefault(view["capture"], session) != session
                or (parent and _LOG[parent][1:4] != (plate, session, lot))
            ):
                raise ValueError("Inconsistent practice context.")
            label = mapping.harmonize(source, {101: "A1", 102: "B1"}[source], ((term, text),))
            if label["label_review_required"] == view["resolved"]:
                raise ValueError("Review practice labels before reporting.")
            rows.append(
                analytics.Entry(
                    code,
                    source,
                    plate,
                    group["id"],
                    group["role"],
                    label["category"],
                    label["label_review_required"],
                    issue,
                    session,
                    lot,
                    parent is not None,
                    parent,
                )
            )
    return tuple(rows)


def example():
    plan = allocation.report(allocation.example())
    if not plan["can_lock"]:
        raise ValueError("Invalid reference example.")
    return Ledger("fictional_example", _context(plan))


def locked(snapshot):
    receipt = allocation.locked(snapshot)
    return Ledger("locked_exercise", _context(receipt["plan"]), receipt["plan_sha256"])


def imported(samples):
    groups = allocation.imported(samples)["groups"]
    membership = {code: g["id"] for g in groups for code in g["views"]}
    rows = tuple(
        analytics.Entry(
            r["sample"],
            r["source"],
            r["parent"],
            membership[r["sample"]],
            "Unassigned",
            r["category"],
            r["label_review_required"],
            "unassigned",
            None,
            None,
            None,
        )
        for r in dataset_labels.report(samples)["rows"]
    )
    return Ledger("unassigned_practice_views", rows)
