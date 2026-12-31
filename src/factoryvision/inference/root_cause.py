"""Structured, append-only human investigations within one retained inspection case."""

from dataclasses import dataclass
from uuid import uuid4

from factoryvision.inference import inspection_access as access
from factoryvision.inference import (
    metal_surface,
    reinspection,
    surface_annotation,
    surface_map,
    surface_measurement,
    surface_workflow,
    traceability,
)
from factoryvision.inference.probe_accounts import valid_alias

DEFECTS = (
    "Scratch",
    "Crack",
    "Dent",
    "Chip",
    "Discoloration",
    "Contamination",
    "Deformation",
    "Missing component",
    "Other",
)
CAUSES = (
    "Material variation",
    "Tool wear",
    "Equipment fault",
    "Setup or alignment",
    "Process settings",
    "Contamination",
    "Handling or transport",
    "Assembly",
    "Storage conditions",
    "Other identified cause",
)
EVIDENCE = (
    "Physical examination",
    "Dimensional measurement",
    "Machine diagnostics",
    "Process records",
    "Controlled reproduction",
    "Material test",
)
SUSPECTED, CONFIRMED, UNKNOWN = "Suspected", "Confirmed", "Unknown"
UNASSESSED = "Not assessed"
BASIS = {
    SUSPECTED: ("Visual observation", *EVIDENCE),
    CONFIRMED: EVIDENCE,
    UNKNOWN: ("Insufficient evidence", "Conflicting evidence", "Hypothesis ruled out"),
}
MAX_REVISIONS = 32
_PARENTS = {"manual": ("manual_cases", "id"), "visual": ("fv_visual", "identity")}


@dataclass(frozen=True)
class Finding:
    defect: str
    status: str
    cause: str | None
    basis: str

    @property
    def label(self):
        return f"{self.status} · {self.cause}" if self.cause else UNKNOWN


@dataclass(frozen=True)
class Revision:
    stamp: int
    actor: str | None
    role: str
    finding: Finding


def _check(ok):
    if not ok:
        raise ValueError("Invalid cause investigation.")


def options(previous, role):
    if role in ("owner", "supervisor"):
        return (SUSPECTED, CONFIRMED, UNKNOWN)
    if (
        role == "operator"
        and len(previous) < MAX_REVISIONS - 1
        and (not previous or previous[-1].finding.status != CONFIRMED)
    ):
        return (SUSPECTED, UNKNOWN)
    return ()


def editor_role():
    if not access.actor():
        return "owner"
    if access.can("confirm_cause"):
        return "supervisor"
    return "operator" if access.can("investigate") else "reader"


def _validate(finding, previous, role):
    _check(type(finding) is Finding)
    _check(type(finding.defect) is str and finding.defect in DEFECTS)
    _check(type(finding.status) is str and finding.status in options(previous, role))
    _check(type(finding.basis) is str and finding.basis in BASIS[finding.status])
    if finding.status == UNKNOWN:
        _check(finding.cause is None)
    else:
        _check(type(finding.cause) is str and finding.cause in CAUSES)
    _check(len(previous) < MAX_REVISIONS and (not previous or previous[-1].finding != finding))


def _schema(kind):
    table, key = _PARENTS[kind]
    return f"""CREATE TABLE fv_causes (
    parent TEXT NOT NULL REFERENCES {table}({key}) ON DELETE CASCADE,
    revision INTEGER NOT NULL, stamp INTEGER NOT NULL, actor TEXT, role TEXT NOT NULL,
    defect TEXT NOT NULL, status TEXT NOT NULL, cause TEXT, basis TEXT NOT NULL,
    PRIMARY KEY(parent,revision)
) STRICT"""


def schema_matches(db, kind, base):
    version = traceability.version(db)
    if kind == "manual" and version >= 5000:
        base = [*base, surface_workflow.RULES, surface_workflow.STEPS]
        version -= 1000
    if kind == "manual" and version >= 4000:
        base = [*base, surface_map.TABLE]
        version -= 1000
    if kind == "manual" and version >= 3000:
        base = [*base, surface_measurement.TABLE]
        version -= 1000
    if kind == "manual" and version >= 2000:
        base = [*base, surface_annotation.TABLE]
        version -= 1000
    if version >= 1000:
        if kind == "manual":
            base = [*base, metal_surface.TABLE]
        version -= 1000
    if version >= 100:
        base = [*base, _schema(kind)]
        version -= 100
    allowed = (1, 11, 21) if kind == "manual" else (1, 2, 11, 12, 21, 22)
    return version in allowed and reinspection.schema_matches(db, kind, base)


def histories(db, now, limit, *, key=None):
    if traceability.version(db) % 1000 < 100:
        return {}
    sql = "SELECT parent,revision,stamp,actor,role,defect,status,cause,basis FROM fv_causes "
    args = []
    if key is not None:
        sql += "WHERE parent=? "
        args.append(key)
    sql += "ORDER BY parent,revision LIMIT ?"
    rows = {}
    for parent, index, stamp, actor, role, *values in db.execute(
        sql, (*args, limit * MAX_REVISIONS + 1)
    ):
        prior = rows.setdefault(parent, [])
        _check(len(rows) <= limit and index == len(prior) + 1)
        _check(0 < stamp <= now and (not prior or stamp >= prior[-1].stamp))
        if access.attributed_rows():
            _check(valid_alias(actor) and role in ("operator", "supervisor"))
        else:
            _check(actor is None and role == "owner")
        finding = Finding(*values)
        _validate(finding, prior, role)
        prior.append(Revision(stamp, actor, role, finding))
    return {key: tuple(values) for key, values in rows.items()}


def validate_history(case):
    if case.causes:
        _check(case.causes[0].stamp >= case.saved)
        _check(all(r.finding.defect in case.defect_options for r in case.causes))
    return case


def permission(finding):
    return (
        "confirm_cause"
        if type(finding) is Finding and finding.status == CONFIRMED
        else "investigate"
    )


def record(db, kind, case, now, finding, *, acknowledged):
    """The enclosing store checks the current grant and version before this call."""
    _check(acknowledged is True)
    role = editor_role()
    _validate(finding, case.causes, role)
    _check(finding.defect in case.defect_options)
    version = traceability.version(db)
    if version % 1000 < 100:
        db.execute(_schema(kind))
        db.execute(f"PRAGMA user_version={version + 100}")
    db.execute(
        "INSERT INTO fv_causes VALUES (?,?,?,?,?,?,?,?,?)",
        (
            case.key,
            len(case.causes) + 1,
            now,
            access.actor(),
            role,
            finding.defect,
            finding.status,
            finding.cause,
            finding.basis,
        ),
    )
    table, key = _PARENTS[kind]
    db.execute(f"UPDATE {table} SET version=? WHERE {key}=?", (uuid4().hex, case.key))


def summary(case):
    if not case.causes:
        return ""
    latest = case.causes[-1].finding
    return f" · {latest.defect} · Cause {latest.label}"
