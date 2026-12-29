"""Bounded projections for the local operations dashboard. No model or camera access."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from statistics import median

from factoryvision.inference import (
    follow_up,
    manual_store,
    model_registry,
    traceability,
    visual_store,
)
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference.review import Decision

LIMIT = 500


@dataclass(frozen=True)
class Job:
    source: str
    key: str
    version: str
    label: str


@dataclass(frozen=True)
class Assignments:
    pending: int
    overdue: int
    triage: int
    reopened: int
    teams: tuple
    jobs: tuple[Job, ...]


def assignments(root):
    access.require(root, "operations")
    inventory = visual_store.inventory(root)
    today = follow_up.day(inventory.as_of)
    active = sorted(
        (e for e in inventory.entries if e.current and e.current.pending),
        key=lambda e: (
            e.current.due,
            follow_up.PRIORITIES.index(e.current.priority),
            e.saved,
            e.key,
        ),
    )
    waiting = sorted(
        (
            e
            for e in inventory.entries
            if not e.current and e.info.decision == Decision.NEEDS_FURTHER_REVIEW
        ),
        key=lambda e: (e.saved, e.key),
    )
    teams = {}
    jobs = []
    late = 0
    for entry in active:
        plan = entry.current
        overdue = plan.overdue(today)
        late += int(overdue)
        name = f"Team {plan.team}"
        counts = teams.setdefault(name, [0, 0])
        counts[0] += 1
        counts[1] += int(overdue)
        label = f"{'Overdue' if overdue else 'Due'} {plan.due} · {name} · {plan.priority}"
        jobs.append(Job("visual", entry.key, entry.version, label))
    jobs.extend(Job("visual", e.key, e.version, "Awaiting triage") for e in waiting)
    reopened = sum(
        change.plan.state == follow_up.State.REOPENED
        for e in inventory.entries
        for change in e.history
    )
    return Assignments(
        len(active),
        late,
        len(waiting),
        reopened,
        tuple((team, *counts) for team, counts in teams.items()),
        tuple(jobs),
    )


@dataclass(frozen=True)
class Reviews:
    observations: int
    pending: int
    completed: int
    median_seconds: float | None
    jobs: tuple[Job, ...]


def reviews(root):
    access.require(root, "operations")
    cases = manual_store.cases(root)
    pending = sorted(
        (e for e in cases if e.status == manual_store.PENDING), key=lambda e: (e.saved, e.key)
    )
    durations = [(e.reviewed - e.saved) / 1_000_000 for e in cases if e.reviewed is not None]
    jobs = tuple(
        Job(
            "manual",
            e.key,
            e.version,
            f"{e.product} · {e.first.severity} · {visual_store.utc(e.saved)}",
        )
        for e in pending
        if e.author != access.actor()
    )
    return Reviews(
        len(cases) + len(durations),
        len(pending),
        len(durations),
        median(durations) if durations else None,
        jobs,
    )


@dataclass(frozen=True)
class Period:
    start: datetime
    end: datetime
    runs: int
    inputs: int
    results: int
    flags: int
    assessed: int
    traced: int
    items: int
    limited: bool


def _period(db, start, end):
    runs = inputs = results = flags = assessed = traced = 0
    items = set()
    rows = (
        []
        if db is None
        else db.execute(
            "SELECT * FROM fv_inspections WHERE recorded>=? AND recorded<? "
            "ORDER BY recorded DESC,run_id DESC LIMIT ?",
            (
                start.isoformat(timespec="microseconds"),
                end.isoformat(timespec="microseconds"),
                LIMIT + 1,
            ),
        ).fetchall()
    )
    for row in rows[:LIMIT]:
        run = history._decode(row)
        links = traceability.for_parent(db, run.run_id)
        if links and set(links) != {m.image_id for m in run.measurements}:
            raise history.HistoryError("Invalid production assignments.")
        runs += 1
        inputs += run.inputs
        results += len(run.measurements)
        flags += sum(m.flag is True for m in run.measurements)
        assessed += sum(m.flag is not None for m in run.measurements)
        traced += len(links)
        items.update(link.trace.item for link in links.values())
    return Period(
        start, end, runs, inputs, results, flags, assessed, traced, len(items), len(rows) > LIMIT
    )


def trends(root):
    """Two equal, half-open UTC intervals. Never mix manual records into model totals."""
    access.require(root, "operations")
    end = datetime.now(UTC)
    week = timedelta(days=7)
    with history._database(root) as db:
        return (_period(db, end - week, end), _period(db, end - 2 * week, end - week))


def evidence(root, category):
    access.require(root, "evidence")
    access.check(category in ("cashew", "metalparts"))
    return tuple(
        e for e in model_registry.experiment_index() if e.category == category and e.model_id
    )
