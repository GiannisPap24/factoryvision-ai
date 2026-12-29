"""Optional scalar history for a single trusted local workspace. No image storage."""

import hashlib
import json
import math
import re
import sqlite3
import stat
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4

from factoryvision.inference import inspection_access as access
from factoryvision.inference import reporting, review
from factoryvision.inference import traceability as trace
from factoryvision.inference.probe_journal import checked_local_path

FILE = Path(".factoryvision") / "inspections.sqlite3"
WORKFLOWS = ("Inspect", "Compare", "Batch")
CATEGORIES = ("cashew", "metalparts")
PAGE_SIZE = 10
EXPORT_LIMIT = 100
ISSUES = ("incomplete", "rejected", "failed", "skipped")
_SCHEMA = """CREATE TABLE fv_inspections (
    run_id TEXT PRIMARY KEY, recorded TEXT NOT NULL, category TEXT NOT NULL,
    workflow TEXT NOT NULL, inputs INTEGER NOT NULL CHECK(inputs BETWEEN 1 AND 20),
    results INTEGER NOT NULL CHECK(results BETWEEN 1 AND 20),
    elapsed REAL NOT NULL CHECK(elapsed >= 0),
    details TEXT NOT NULL CHECK(length(details) <= 16384)
) STRICT"""
_VERSION = 1
_APP_ID = 0x46564831  # FVH1
_BY_DATE = "CREATE INDEX fv_recorded ON fv_inspections(recorded)"


class HistoryError(ValueError):
    """Fixed messages only. The caller must not display raw filesystem or SQLite errors."""


def _check(valid):
    if not valid:
        raise HistoryError("Inspection history is incompatible or invalid.")


@dataclass(frozen=True)
class Measurement:
    image_id: str
    model_id: str
    score: float
    threshold: float | None
    flag: bool | None
    artifact: str
    inference_ms: float


@dataclass(frozen=True)
class Run:
    run_id: str
    recorded: str
    category: str
    workflow: str
    measurements: tuple[Measurement, ...]
    rejected: int = 0
    failed: int = 0
    skipped: int = 0

    @property
    def inputs(self):
        return len(self.measurements) if self.workflow == "Batch" else 1

    def row(self):
        """Project only known scalars. Revalidate model, threshold, flag and artifact."""
        _check(self.category in CATEGORIES and self.workflow in WORKFLOWS)
        stamp = datetime.fromisoformat(self.recorded)
        _check(stamp.tzinfo == UTC and self.recorded == stamp.isoformat(timespec="microseconds"))
        _check(re.fullmatch(r"[a-f0-9]{32}", self.run_id))
        _check(type(self.measurements) is tuple and 1 <= len(self.measurements) <= 20)
        counts = (self.rejected, self.failed, self.skipped)
        _check(all(type(n) is int and n >= 0 for n in counts))
        selected = self.inputs + sum(counts)
        _check(selected <= 20)
        for m in self.measurements:
            _check(type(m) is Measurement)
            review.Evidence(
                "fvi1-" + self.run_id,
                m.image_id,
                self.category,
                m.model_id,
                m.score,
                m.threshold,
                m.flag,
                m.artifact,
            )
            reporting.number(m.inference_ms)
        models = {m.model_id for m in self.measurements}
        images = [int(m.image_id[-3:]) for m in self.measurements]
        if self.workflow == "Batch":
            _check(len(models) == 1 and images == sorted(set(images)) and max(images) <= selected)
        else:
            _check(not sum(counts) and set(images) == {1} and len(models) == len(images))
            _check(self.workflow == "Compare" or len(images) == 1)
        elapsed = sum(m.inference_ms for m in self.measurements)
        _check(math.isfinite(elapsed))
        details = json.dumps(
            {"items": [asdict(m) for m in self.measurements], "counts": counts},
            allow_nan=False,
            separators=(",", ":"),
        )
        return (
            self.run_id,
            self.recorded,
            self.category,
            self.workflow,
            self.inputs,
            len(self.measurements),
            elapsed,
            details,
        )


def _identity():
    return uuid4().hex, datetime.now(UTC).isoformat(timespec="microseconds")


def from_inspection(category, results, *, compare):
    return Run(
        *_identity(),
        category,
        "Compare" if compare else "Inspect",
        tuple(
            Measurement(
                "Image 001",
                r.model_id,
                r.score,
                r.threshold,
                r.above_threshold,
                r.artifact_sha256,
                r.inference_ms,
            )
            for r in results
        ),
    )


def from_batch(batch):
    report = reporting.create_report(batch)
    rows = tuple(
        Measurement(
            r.image_id,
            report.model.model_id,
            r.score,
            r.threshold,
            r.research_anomaly_flag,
            r.artifact_sha256,
            r.inference_ms,
        )
        for r in report.rows
        if r.status == "inspected"
    )
    if not rows:
        return None
    counts = report.summary
    return Run(
        *_identity(),
        report.model.category,
        "Batch",
        rows,
        counts.rejected,
        counts.failed,
        counts.skipped,
    )


def _decode(row):
    details = json.loads(row[-1])
    items = tuple(Measurement(**m) for m in details["items"])
    run = Run(*row[:4], items, *details["counts"])
    _check(run.row() == row)
    return run


@contextmanager
def _owner(root, create, write):
    path = checked_local_path(Path(root) / FILE)
    sidecar = False
    for suffix in ("", "-journal", "-wal", "-shm"):
        candidate = checked_local_path(path.with_name(path.name + suffix))
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        _check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
        if suffix:
            sidecar = True
    new = False
    if not path.exists():
        _check(not sidecar)
        if not create:
            yield None, False
            return
        path.parent.mkdir(mode=0o700, exist_ok=True)
        try:
            with path.open("xb"):
                new = True
        except FileExistsError:
            pass
    url = path.as_uri() + ("?mode=rw" if write else "?mode=ro")
    with closing(sqlite3.connect(url, uri=True, timeout=1)) as db, db:
        yield db, new


@contextmanager
def _database(root, action="view", target="", *, write=False, create=False):
    """Reads never create files. Refuse an unknown database, link or sidecar."""
    try:
        with access.storage(
            root, "history", action, target, create, lambda: _owner(root, create, write)
        ) as (db, new, _):
            if db is None:
                yield None
                return
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if new:
                db.execute(_SCHEMA)
                db.execute(_BY_DATE)
                db.execute(f"PRAGMA application_id={_APP_ID}")
                db.execute(f"PRAGMA user_version={_VERSION}")
            _check(db.execute("PRAGMA application_id").fetchone() == (_APP_ID,))
            _check(trace.version(db) in (_VERSION, _VERSION + 10))
            _check(trace.check_schema(db, "history", [_SCHEMA, _BY_DATE]))
            yield db
    except HistoryError:
        raise
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
    ) as exc:
        raise HistoryError("Local history unavailable. Check storage and try again.") from exc


def append(root, run, *, production=None):
    """One transaction per published run. A repeated ID may only repeat the identical event."""
    try:
        _check(type(run) is Run)
        row = run.row()
        links = {} if production is None else production
        if production is not None:
            trace.validate(links, (m.image_id for m in run.measurements))
            links = links.copy()
    except (ValueError, TypeError, OverflowError) as exc:
        raise HistoryError("Invalid history record.") from exc
    with _database(root, "record", run.run_id, write=True, create=True) as db:
        existing = db.execute(
            "SELECT * FROM fv_inspections WHERE run_id=?", (run.run_id,)
        ).fetchone()
        if existing is None:
            db.execute("INSERT INTO fv_inspections VALUES (?,?,?,?,?,?,?,?)", row)
            trace.attach(db, "history", run.run_id, links)
        else:
            _check(existing == row)
            stored = trace.for_parent(db, run.run_id)
            _check({image: item.trace for image, item in stored.items()} == links)
            _check(all(item.operator == access.actor() for item in stored.values()))


def find_production(root, query):
    """Match saved inputs, grouping Compare methods by input instead of counting them twice."""
    with _database(root) as db:
        if db is None or trace.version(db) < 10:
            return []
        clauses = []
        values = []
        for field, value in zip(("product", "lot", "serial"), query.values(), strict=True):
            if value:
                clauses.append(f"t.{field}=?")
                values.append(trace.code(value))
        _check(bool(clauses))
        rows = db.execute(
            "SELECT r.*,t.image FROM fv_trace t JOIN fv_inspections r ON r.run_id=t.parent WHERE "
            + " AND ".join(clauses)
            + " ORDER BY r.recorded DESC,r.run_id DESC,t.image DESC LIMIT ?",
            (*values, trace.PAGE + 1),
        )
        records = []
        for row in rows:
            run = _decode(row[:-1])
            image = row[-1]
            links = trace.for_parent(db, run.run_id)
            _check(set(links) == {m.image_id for m in run.measurements})
            link = links[image]
            _check(query.matches(link))
            records.append(
                trace.Record(run.recorded, run.workflow, run.run_id, image, run.category, link)
            )
        return records


def production_links(root, run):
    """Return local production codes only for the selected, still-current run."""
    with _database(root, "view", run.run_id) as db:
        links = trace.for_parent(db, run.run_id)
        if links:
            current = db.execute(
                "SELECT * FROM fv_inspections WHERE run_id=?", (run.run_id,)
            ).fetchone()
            _check(current == run.row())
            _check(set(links) == {m.image_id for m in run.measurements})
        return links


@dataclass(frozen=True)
class Filters:
    """A fixed UTC date window survives pagination and export preparation."""

    category: str | None = None
    workflow: str | None = None
    dates: tuple[date, date] | None = None
    prefix: str = ""
    issue: str | None = None

    def query(self):
        _check(self.category is None or self.category in CATEGORIES)
        _check(self.workflow is None or self.workflow in WORKFLOWS)
        _check(self.issue is None or self.issue in ISSUES)
        _check(
            type(self.prefix) is str
            and (not self.prefix or re.fullmatch("[a-f0-9]{4,32}", self.prefix))
        )
        clause = """ FROM fv_inspections WHERE (? IS NULL OR category=?)
            AND (? IS NULL OR workflow=?)"""
        args = (self.category, self.category, self.workflow, self.workflow)
        if self.dates is not None:
            _check(
                type(self.dates) is tuple
                and len(self.dates) == 2
                and all(type(d) is date for d in self.dates)
                and self.dates[0] <= self.dates[1]
            )
            # All saved timestamps are canonical ISO strings in UTC. Include both days.
            clause += " AND recorded BETWEEN ? AND ?"
            args += (
                self.dates[0].isoformat(),
                datetime.combine(self.dates[1], time.max, tzinfo=UTC).isoformat(),
            )
        if self.prefix:
            clause += " AND instr(run_id, ?) = 1"
            args += (self.prefix,)
        if self.issue:
            clause += " AND workflow='Batch'"
            indices = range(3) if self.issue == "incomplete" else [ISSUES.index(self.issue) - 1]
            clause += (
                " AND ("
                + " OR ".join(f"json_extract(details, '$.counts[{i}]') > 0" for i in indices)
                + ")"
            )
        return clause, args


@dataclass(frozen=True)
class Page:
    runs: tuple[Run, ...] = ()
    count: int = 0
    inputs: int = 0
    mean_ms: float | None = None
    index: int = 0
    # Compare under the write lock before a destructive confirmation.
    snapshot: tuple[int, str] | None = None
    filters: Filters = Filters()


def _snapshot(db):
    # A count and the newest ID alone miss substitutions elsewhere in the list.
    digest = hashlib.sha256()
    size = 0
    for (run_id,) in db.execute("SELECT run_id FROM fv_inspections ORDER BY rowid"):
        _check(re.fullmatch(r"[a-f0-9]{32}", run_id))
        digest.update(run_id.encode("ascii"))
        size += 1
    return (size, digest.hexdigest()) if size else None


@dataclass(frozen=True)
class DailyActivity:
    day: date
    runs: int = 0
    inputs: int = 0


def _window(days):
    today = datetime.now(UTC).date()
    return today - timedelta(days=days - 1), today + timedelta(days=1)


def week(root):
    """Seven UTC calendar dates, including today. Fetch counts only."""
    start, stop = _window(7)
    with _database(root) as db:
        counts = {}
        if db is not None:
            for day, runs, inputs in db.execute(
                """SELECT substr(recorded,1,10), count(*), sum(inputs) FROM fv_inspections
                WHERE recorded >= ? AND recorded < ? GROUP BY 1""",
                (start.isoformat(), stop.isoformat()),
            ):
                day = date.fromisoformat(day)
                _check(start <= day < stop and runs <= inputs <= 20 * runs)
                counts[day] = DailyActivity(day, runs, inputs)
    dates = (start + timedelta(days=i) for i in range(7))
    return tuple(counts.get(day, DailyActivity(day)) for day in dates)


def browse(
    root, *, category=None, workflow=None, days=None, page=0, dates=None, prefix="", issue=None
):
    _check(type(page) is int and page >= 0)
    if days is not None:
        _check(type(days) is int and days in (7, 30, 90) and dates is None)
        start, stop = _window(days)
        dates = start, stop - timedelta(days=1)
    filters = Filters(category, workflow, dates, prefix, issue)
    clause, args = filters.query()
    with _database(root) as db:
        if db is None:
            return Page()
        count, inputs, mean = db.execute(
            "SELECT count(*), coalesce(sum(inputs),0), sum(elapsed)/sum(results)" + clause, args
        ).fetchone()
        _check(mean is None or math.isfinite(mean))
        index = min(page, max(0, (count - 1) // PAGE_SIZE))
        rows = db.execute(
            "SELECT *" + clause + " ORDER BY recorded DESC, rowid DESC LIMIT ? OFFSET ?",
            (*args, PAGE_SIZE, index * PAGE_SIZE),
        )
        return Page(
            tuple(_decode(row) for row in rows), count, inputs, mean, index, _snapshot(db), filters
        )


def recent_before(root, *, category, before):
    """One read transaction for a current review. Never include the just-published run."""
    _check(category in CATEGORIES and type(before) is str)
    with _database(root) as db:
        if db is None:
            return (), False
        stamp = datetime.fromisoformat(before)
        _check(stamp.tzinfo == UTC and before == stamp.isoformat(timespec="microseconds"))
        rows = db.execute(
            """SELECT * FROM fv_inspections WHERE category=? AND recorded < ?
            ORDER BY recorded DESC, rowid DESC LIMIT ?""",
            (category, before, EXPORT_LIMIT + 1),
        ).fetchall()
        return tuple(_decode(row) for row in rows[:EXPORT_LIMIT]), len(rows) > EXPORT_LIMIT


def export_selection(root, page, run_id=None):
    return _selection(root, page, run_id, "export")


def view_selection(root, page):
    """Bounded comparison within Reports. No file generation."""
    if not access.protected(root):
        return export_selection(root, page)
    return _selection(root, page, None, "view")


def _selection(root, page, run_id, action):
    """Read the selected run or all visible matches in a single bounded snapshot."""
    _check(type(page) is Page and type(page.filters) is Filters and page.snapshot is not None)
    if run_id is not None:
        _check(any(r.run_id == run_id for r in page.runs))
    else:
        _check(0 < page.count <= EXPORT_LIMIT)
    clause, args = page.filters.query()
    if run_id is not None:
        clause += " AND run_id=?"
        args += (run_id,)
    with _database(root, action, run_id) as db:
        if db is None or _snapshot(db) != page.snapshot:
            raise HistoryError("History changed. Refresh and review the selection before export.")
        rows = db.execute(
            "SELECT *" + clause + " ORDER BY recorded DESC, rowid DESC LIMIT ?",
            (*args, EXPORT_LIMIT + 1),
        )
        runs = tuple(_decode(row) for row in rows)
        _check(len(runs) == (1 if run_id is not None else page.count))
        if run_id is not None:
            _check(runs[0] in page.runs)
        else:
            start = page.index * PAGE_SIZE
            _check(runs[start : start + PAGE_SIZE] == page.runs)
        return runs


def remove(root, *, snapshot, run_id):
    """A null run_id explicitly selects the complete, unfiltered confirmed snapshot."""
    with _database(root, "delete", run_id, write=True) as db:
        if db is None or snapshot is None or _snapshot(db) != snapshot:
            raise HistoryError("History changed. Review the current list before deleting.")
        if run_id is None:
            db.execute("DELETE FROM fv_inspections")
        else:
            deleted = db.execute("DELETE FROM fv_inspections WHERE run_id=?", (run_id,))
            _check(deleted.rowcount == 1)
