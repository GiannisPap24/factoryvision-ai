"""Station quality instructions and human decisions on a retained matte plate case."""

import re
from dataclasses import dataclass
from math import ulp
from uuid import uuid4

from factoryvision.inference import inspection_access as access
from factoryvision.inference import (
    metal_surface,
    surface_annotation,
    surface_map,
    surface_measurement,
    traceability,
)
from factoryvision.inference.probe_accounts import valid_alias

MAX_RULES = 64
MAX_STEPS = 32
RULES = """CREATE TABLE fv_quality_rules (
    revision INTEGER PRIMARY KEY, stamp INTEGER NOT NULL, actor TEXT NOT NULL,
    instruction TEXT UNIQUE NOT NULL, marks INTEGER NOT NULL, grade TEXT NOT NULL,
    length_um INTEGER
) STRICT"""
STEPS = """CREATE TABLE fv_quality_steps (
    parent TEXT NOT NULL REFERENCES fv_surface(parent) ON DELETE CASCADE,
    sequence INTEGER NOT NULL, stamp INTEGER NOT NULL, actor TEXT NOT NULL,
    revision INTEGER NOT NULL REFERENCES fv_quality_rules(revision),
    source TEXT NOT NULL, result TEXT UNIQUE NOT NULL, checks INTEGER NOT NULL,
    action TEXT NOT NULL, reason TEXT NOT NULL, exception TEXT,
    PRIMARY KEY(parent,sequence)
) STRICT"""
INVALID = "Quality review unavailable. Refresh the case and check the instruction."
HOLD = "Hold for quality review"
RETAKE = "Request fresh inspection"
REWORK = "Require rework"
APPROVE = "Approve inspected area"
EXCEPTION = "Approve by exception"
REOPEN = "Reopen quality review"
FINAL = (REWORK, APPROVE, EXCEPTION)
REASONS = {
    HOLD: ("Awaiting evidence", "Escalated to quality", "Instruction not applicable"),
    RETAKE: ("Image unsuitable", "Confirm apparent finding", "Check after rework"),
    REWORK: ("Repair required by instruction", "Confirmed surface damage"),
    APPROVE: ("Inspection meets instruction",),
    EXCEPTION: ("Documented engineering concession", "Documented customer concession"),
    REOPEN: ("Decision correction", "New evidence to review"),
}

NO_LINK = "Missing production link"
UNSUITABLE = "Image unsuitable or assessment unresolved"
PENDING = "Independent observation missing"
CONFLICT = "Observations disagree or are inconclusive"
LOCATION = "A location is unconfirmed or disputed"
TRUNCATED = "A trace reaches the crop edge"
UNMAPPED = "Scratch has no measured trace"
OTHER = "Outside the scratch inspection scope"
AFTER = "Rework needs a separate fresh inspection"
CAUSE = "Cause investigation remains open"
UNGRADED = "Missing provisional severity"
SEVERE = "Severity exceeds the instruction"
UNSCALED = "A required physical scale is missing"
COUNT = "Finding count exceeds the limit"
LENGTH = "Traced length exceeds the limit"
# Persist only ordered reason flags, never trace geometry or measurements.
CHECKS = (
    NO_LINK,
    UNSUITABLE,
    PENDING,
    CONFLICT,
    LOCATION,
    TRUNCATED,
    UNMAPPED,
    OTHER,
    AFTER,
    CAUSE,
    UNGRADED,
    SEVERE,
    UNSCALED,
    COUNT,
    LENGTH,
)
NUMERIC = (COUNT, LENGTH)
GRADES = surface_measurement.GRADES[:2]


def _check(ok):
    if not ok:
        raise ValueError(INVALID)


def code(value):
    return type(value) is str and bool(re.fullmatch(r"[A-Z][A-Z0-9-]{2,23}", value))


@dataclass(frozen=True)
class Limits:
    instruction: str
    marks: int
    grade: str
    length_um: int | None = None

    def validate(self):
        _check(code(self.instruction))
        _check(type(self.marks) is int and 0 <= self.marks <= surface_map.MAX_FINDINGS)
        _check(type(self.grade) is str and self.grade in GRADES)
        _check(
            self.length_um is None
            or type(self.length_um) is int
            and 0 < self.length_um <= 1_000_000_000
        )


@dataclass(frozen=True)
class Rule:
    number: int
    stamp: int
    actor: str
    limits: Limits


@dataclass(frozen=True)
class Decision:
    action: str
    reason: str
    exception: str | None = None


@dataclass(frozen=True)
class Step:
    stamp: int
    actor: str
    number: int
    source: str
    result: str
    checks: tuple[str, ...]
    decision: Decision


def current(case):
    if case.steps and case.has_crop:
        latest = case.steps[-1]
        if latest.result == case.version and latest.number == case.rules[-1].number:
            return latest
    return None


def exceeds(length_mm, limit_um):
    """Absorb floating-point arithmetic noise only, without display rounding."""
    limit = limit_um / 1000
    return length_mm - limit > 8 * ulp(limit)


def evaluate(case, limits):
    """Fixed evidence requirements take precedence over configurable limits."""
    limits.validate()
    _check(case.surface and case.has_crop)
    failures = set()
    if not case.production:
        failures.add(NO_LINK)
    if case.surface.flags or case.surface.outcome == metal_surface.UNABLE:
        failures.add(UNSUITABLE)
    if (case.requested or case.first.defect != "No visible defect") and not case.second:
        failures.add(PENDING)
    if case.second:
        if case.first.defect == "Scratch":
            if case.second.defect != "Scratch" or (
                case.annotation and case.annotation.grade and not case.grade_agrees
            ):
                failures.add(CONFLICT)
        elif case.second != case.first or case.second.defect == "Unclear":
            failures.add(CONFLICT)
    if case.repair:
        failures.add(AFTER)
    if case.causes and case.causes[-1].finding.status != "Confirmed":
        failures.add(CAUSE)
    if case.first.defect == "Scratch" and not case.annotation:
        failures.add(UNMAPPED)
    if case.first.defect not in ("Scratch", "No visible defect"):
        failures.add(OTHER)
    if len(case.findings) > limits.marks:
        failures.add(COUNT)
    for item in case.findings:
        if item.defect != "Scratch":
            failures.add(OTHER)
        if item.line.verdict != surface_annotation.VERDICTS[0]:
            failures.add(LOCATION)
        if not item.line.grade:
            failures.add(UNGRADED)
        elif item.line.grade.level not in GRADES[: GRADES.index(limits.grade) + 1]:
            failures.add(SEVERE)
        size = surface_map.size(case.frame, item.box, case.box, case.crop_size)
        m = surface_measurement.measure(
            item.line, size, surface_map.bounds(case.frame, item.box), case.surface
        )
        if m.edge:
            failures.add(TRUNCATED)
        if limits.length_um is not None:
            if not m.millimetres:
                failures.add(UNSCALED)
            elif exceeds(m.millimetres.length, limits.length_um):
                failures.add(LENGTH)
    return tuple(flag for flag in CHECKS if flag in failures)


def _options(checks, rule, actor, case, closed):
    if closed:
        return (REOPEN,)
    choices = [HOLD, RETAKE]
    if not checks:
        choices.append(APPROVE)
    elif set(checks) <= set(NUMERIC) and actor not in (rule.actor, case.reviewer):
        choices.append(EXCEPTION)
    if case.first.defect == "Scratch" and set(checks) <= {*NUMERIC, SEVERE}:
        choices.append(REWORK)
    return tuple(choices)


def options(case, actor):
    if (
        not case.rules
        or not case.has_crop
        or not actor
        or actor == case.author
        or len(case.steps) >= MAX_STEPS
    ):
        return ()
    last = current(case)
    rule = case.rules[-1]
    return _options(
        evaluate(case, rule.limits), rule, actor, case, last and last.decision.action in FINAL
    )


def _validate_step(step, previous, case, rules, now):
    d = step.decision
    _check(1 <= step.number <= len(rules))
    rule = rules[step.number - 1]
    _check(max(case.saved, rule.stamp) <= step.stamp <= now)
    _check(valid_alias(step.actor) and step.actor != case.author)
    _check(all(re.fullmatch("[0-9a-f]{32}", v) for v in (step.source, step.result)))
    _check(step.source != step.result)
    prior = previous[-1] if previous else None
    if prior:
        _check(prior.stamp <= step.stamp and prior.number <= step.number)
    same = prior and prior.result == step.source
    _check(not same or (prior.number == step.number and prior.decision != d))
    _check(
        d.action
        in _options(step.checks, rule, step.actor, case, same and prior.decision.action in FINAL)
    )
    _check(d.reason in REASONS[d.action])
    _check(code(d.exception) if d.action == EXCEPTION else d.exception is None)


def rules(db, now):
    if traceability.version(db) < 5000:
        return ()
    _check(access.attributed_rows())
    items = []
    for number, stamp, actor, *fields in db.execute(
        "SELECT * FROM fv_quality_rules ORDER BY revision LIMIT ?", (MAX_RULES + 1,)
    ):
        _check(number == len(items) + 1 and number <= MAX_RULES)
        _check(0 < stamp <= now and (not items or stamp >= items[-1].stamp))
        _check(valid_alias(actor))
        limits = Limits(*fields)
        limits.validate()
        items.append(Rule(number, stamp, actor, limits))
    _check(items)
    return tuple(items)


def histories(db, now, limit, key=None):
    active = rules(db, now)
    found = {}
    if active:
        sql = "SELECT * FROM fv_quality_steps "
        args = ()
        if key is not None:
            sql += "WHERE parent=? "
            args = (key,)
        for parent, seq, stamp, actor, number, source, result, mask, *values in db.execute(
            sql + "ORDER BY parent,sequence LIMIT ?", (*args, limit * MAX_STEPS + 1)
        ):
            steps = found.setdefault(parent, [])
            _check(len(found) <= limit and seq == len(steps) + 1 and seq <= MAX_STEPS)
            _check(0 <= mask < 1 << len(CHECKS))
            flags = tuple(f for i, f in enumerate(CHECKS) if mask & 1 << i)
            steps.append(Step(stamp, actor, number, source, result, flags, Decision(*values)))
    return active, {k: tuple(v) for k, v in found.items()}


def validate_history(case, now, photo):
    for i, step in enumerate(case.steps):
        _check(case.surface and step.stamp < case.saved + photo)
        _validate_step(step, case.steps[:i], case, case.rules, now)
        _check(step.result != case.version or i == len(case.steps) - 1)
    if last := current(case):
        _check(last.checks == evaluate(case, case.rules[-1].limits))
    return case


def publish(db, case, now, limits, confirmed):
    """Activate a new instruction for this station's single matte aluminium workflow."""
    actor = access.actor()
    _check(actor and confirmed is True and case.surface and case.has_crop)
    _check(type(limits) is Limits and len(case.rules) < MAX_RULES)
    limits.validate()
    _check(all(r.limits.instruction != limits.instruction for r in case.rules))
    version = traceability.version(db)
    if version < 5000:
        for threshold, sql in (
            (2000, surface_annotation.TABLE),
            (3000, surface_measurement.TABLE),
            (4000, surface_map.TABLE),
        ):
            if version < threshold:
                db.execute(sql)
        db.execute(RULES)
        db.execute(STEPS)
        db.execute(f"PRAGMA user_version={5000 + version % 1000}")
    db.execute(
        "INSERT INTO fv_quality_rules VALUES (?,?,?,?,?,?,?)",
        (
            len(case.rules) + 1,
            now,
            actor,
            limits.instruction,
            limits.marks,
            limits.grade,
            limits.length_um,
        ),
    )
    # Invalidate every open draft (including V1.9 downloads) in this profile.
    db.execute(
        "UPDATE manual_cases SET version=lower(hex(randomblob(16))) "
        "WHERE id IN (SELECT parent FROM fv_surface) AND crop IS NOT NULL"
    )


def record(db, case, now, decision, confirmed, exception_confirmed):
    actor = access.actor()
    _check(confirmed is True and type(decision) is Decision)
    _check(type(decision.action) is str and type(decision.reason) is str)
    _check(decision.action in options(case, actor))
    _check(exception_confirmed is (decision.action == EXCEPTION))
    rule = case.rules[-1]
    flags = evaluate(case, rule.limits)
    step = Step(now, actor, rule.number, case.version, uuid4().hex, flags, decision)
    _validate_step(step, case.steps, case, case.rules, now)
    mask = sum(1 << CHECKS.index(item) for item in flags)
    db.execute(
        "INSERT INTO fv_quality_steps VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            case.key,
            len(case.steps) + 1,
            now,
            actor,
            rule.number,
            step.source,
            step.result,
            mask,
            decision.action,
            decision.reason,
            decision.exception,
        ),
    )
    db.execute("UPDATE manual_cases SET version=? WHERE id=?", (step.result, case.key))
