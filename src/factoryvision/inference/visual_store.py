"""Private, explicitly curated visual cases in a dedicated local SQLite file."""

import hashlib
import sqlite3
import stat
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from factoryvision.inference import follow_up as flow
from factoryvision.inference import inspection_access as access
from factoryvision.inference import reinspection, root_cause
from factoryvision.inference import traceability as trace
from factoryvision.inference.probe_journal import checked_local_path
from factoryvision.inference.visual_case import Info, Visual, require

FILE = Path(".factoryvision") / "visual-memory.sqlite3"
LIMIT = 500
DAY = 86_400_000_000  # UTC microseconds
PHOTO, ORDINARY, REFERENCE = 30 * DAY, 90 * DAY, 180 * DAY
_APP = 0x46564D31
_SCHEMA = """CREATE TABLE fv_visual (
    identity TEXT PRIMARY KEY, version TEXT UNIQUE NOT NULL,
    saved INTEGER NOT NULL, pinned INTEGER, details TEXT NOT NULL,
    grid BLOB NOT NULL CHECK(length(grid)=4096), crop BLOB,
    CHECK(pinned IS NULL OR pinned>=saved),
    CHECK(length(details)<=4096 AND length(crop)<=196608)
) STRICT"""
_FOLLOW_UP = """CREATE TABLE fv_follow_up (
    identity TEXT NOT NULL REFERENCES fv_visual(identity) ON DELETE CASCADE,
    revision INTEGER NOT NULL, stamp INTEGER NOT NULL,
    state TEXT NOT NULL, team INTEGER NOT NULL, priority TEXT NOT NULL,
    due TEXT NOT NULL, outcome TEXT,
    PRIMARY KEY (identity, revision)
) STRICT"""
_BLIND = """CREATE TABLE fv_blind (
    parent TEXT NOT NULL REFERENCES fv_visual(identity) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK(position BETWEEN 0 AND 2),
    stamp INTEGER NOT NULL, actor TEXT NOT NULL, required INTEGER NOT NULL,
    defect TEXT, severity TEXT, receipt TEXT NOT NULL UNIQUE,
    PRIMARY KEY(parent,position), UNIQUE(parent,actor)
) STRICT"""
_EXPIRES = f"COALESCE(pinned+{REFERENCE},saved+{ORDINARY})"


class StorageError(ValueError):
    """Fixed public messages only."""


def _now():
    return time.time_ns() // 1000


def today():
    return flow.day(_now())


def utc(value):
    return (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=value)).isoformat(
        sep=" ", timespec="seconds"
    ).removesuffix("+00:00") + " UTC"


@dataclass(frozen=True)
class Entry:
    key: str
    version: str
    saved: int
    pinned: int | None
    info: Info
    has_crop: bool
    bytes_used: int
    history: tuple[flow.Change, ...] = ()
    production: trace.Link | None = None
    repair: reinspection.Report | None = None
    causes: tuple[root_cause.Revision, ...] = ()

    @property
    def defect_options(self):
        if self.info.tag in ("Observed normal", "Suspected false alarm"):
            return ()
        return root_cause.DEFECTS

    @property
    def current(self):
        return self.history[-1].plan if self.history else None

    @property
    def photo_until(self):
        return self.saved + PHOTO

    @property
    def expires(self):
        return self.saved + ORDINARY if self.pinned is None else self.pinned + REFERENCE


@dataclass(frozen=True)
class Inventory:
    entries: tuple[Entry, ...]
    file_bytes: int
    schema_version: int = 1
    # Use the same instant for expiry and its presentation without invalidating selections.
    as_of: int = field(default=0, compare=False)

    @property
    def token(self):
        return hashlib.sha256(
            repr([(e.version, e.has_crop) for e in self.entries]).encode()
        ).hexdigest()


def _path(root, filename):
    path = checked_local_path(Path(root) / filename)
    for suffix in ("", "-journal", "-wal", "-shm"):
        part = checked_local_path(path.with_name(path.name + suffix))
        try:
            status = part.lstat()
        except FileNotFoundError:
            continue
        require(
            stat.S_ISREG(status.st_mode) and status.st_nlink == 1 and (not suffix or path.exists())
        )
    return path


def _version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def _expire(db, now):
    db.execute(f"DELETE FROM fv_visual WHERE {_EXPIRES}<=?", (now,))
    db.execute("UPDATE fv_visual SET crop=NULL WHERE crop IS NOT NULL AND saved<=?", (now - PHOTO,))


@contextmanager
def owner_database(root, create, filename):
    """Open one local case store, refusing links and orphaned sidecars."""
    path = _path(root, filename)
    new = False
    if not path.exists():
        if not create:
            yield None, False
            return
        path.parent.mkdir(mode=0o700, exist_ok=True)
        with path.open("xb"):
            new = True
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=1)) as db, db:
        yield db, new


@contextmanager
def _transaction(root, action="view", target="", *, create=False):
    """Only explicit save can create. Check identity and schema before housekeeping."""
    try:
        with access.storage(
            root, "visual", action, target, create, lambda: owner_database(root, create, FILE)
        ) as (db, new, regions):
            if db is None:
                if regions is not None:
                    regions.verify_index([])
                yield None, 0, None
                return
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA foreign_keys=ON")
            require(db.execute("PRAGMA foreign_keys").fetchone() == (1,))
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 262144)
            db.execute("BEGIN IMMEDIATE")
            if new:
                db.execute(_SCHEMA)
                db.execute(f"PRAGMA application_id={_APP}")
                db.execute("PRAGMA user_version=1")
            require(db.execute("PRAGMA application_id").fetchone() == (_APP,))
            version = _version(db)
            expected = [_SCHEMA] if version % 10 == 1 else [_FOLLOW_UP, _SCHEMA]
            if version >= 1000:
                require(access.actor() and 1000 <= version < 2000 and trace.case_version(db) >= 10)
                expected.append(_BLIND)
            require(root_cause.schema_matches(db, "visual", expected))
            now = _now()
            reinspection.expire(db, "visual", regions, now - PHOTO, LIMIT)
            _expire(db, now)
            # A stale action cannot bring back an expired crop by rolling back cleanup.
            db.execute("SAVEPOINT action")
            try:
                yield db, now, regions
            except (StorageError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
                db.execute("ROLLBACK TO action")
                db.commit()
                raise
    except StorageError:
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
        raise StorageError("Visual memory unavailable. Check the private local store.") from exc


def expire(root):
    """Run on startup and reruns. Never initialize storage in an unused workspace."""
    with _transaction(root, "expire"):
        pass


def save(root, visual, *, permitted, production=None):
    if permitted is not True:
        raise StorageError("Confirm permission to retain this case.")
    require(type(visual) is Visual and visual.crop is not None)
    visual.validate()
    image = visual.info.evidence.image_id
    links = {} if production is None else {image: production}
    if links:
        try:
            trace.validate(links, (image,))
        except trace.InvalidTrace as exc:
            raise StorageError("Check the production identity.") from exc
    key = visual.info.key
    with _transaction(root, "review", key, create=True) as (db, now, _):
        if db.execute("SELECT 1 FROM fv_visual WHERE identity=?", (key,)).fetchone():
            raise StorageError(
                "This result is already saved. Its snapshot and expiry are unchanged."
            )
        if db.execute("SELECT count(*) FROM fv_visual").fetchone()[0] >= LIMIT:
            raise StorageError("Visual memory is full. Manage cases in Reports.")
        db.execute(
            "INSERT INTO fv_visual VALUES (?,?,?,NULL,?,?,?)",
            (key, uuid4().hex, now, visual.info.to_json(), visual.grid, visual.crop),
        )
        trace.attach(db, "visual", key, links)
    return key


def _histories(db, now):
    if _version(db) % 10 == 1:
        return {}
    histories = {}
    rows = db.execute(
        f"""SELECT h.identity,revision,stamp,state,team,priority,due,outcome,saved,{_EXPIRES}
        FROM fv_follow_up h LEFT JOIN fv_visual USING(identity)
        ORDER BY h.identity,revision LIMIT ?""",
        (LIMIT * flow.MAX_CHANGES + 1,),
    )
    for key, revision, stamp, state, team, priority, due, outcome, saved, expires in rows:
        changes = histories.setdefault(key, [])
        require(len(histories) <= LIMIT and saved is not None)
        require(revision == len(changes) + 1)
        require((changes[-1].stamp if changes else saved) <= stamp <= now)
        plan = flow.Plan(flow.State(state), team, priority, date.fromisoformat(due), outcome)
        require(plan.due.isoformat() == due)
        previous = changes[-1].plan if changes else None
        require(flow.problem(previous, plan, flow.day(stamp), expires, len(changes)) is None)
        changes.append(flow.Change(stamp, plan))
    return histories


def _inventory(db, now):
    histories = _histories(db, now)
    links = trace.for_cases(db, LIMIT)
    reports = reinspection.listing(db, LIMIT)
    investigations = root_cause.histories(db, now, LIMIT)
    entries = []
    for key, version, saved, pinned, text, size in db.execute(
        """SELECT identity,version,saved,pinned,details,length(crop)
        FROM fv_visual ORDER BY saved DESC,identity LIMIT ?""",
        (LIMIT + 1,),
    ):
        info = Info.decode(text)
        require(
            key == info.key and len(version) == 32 and all(c in "0123456789abcdef" for c in version)
        )
        require(0 < saved <= now and (pinned is None or saved <= pinned <= now))
        require(
            size is None
            or (size == 3 * info.crop_size[0] * info.crop_size[1] and now < saved + PHOTO)
        )
        link = links.pop((key, info.evidence.image_id), None)
        repair = reinspection.report(
            reports.pop(key, None), link, saved, now, size is not None, info.crop_size, PHOTO
        )
        entries.append(
            root_cause.validate_history(
                Entry(
                    key,
                    version,
                    saved,
                    pinned,
                    info,
                    size is not None,
                    4096 + (size or 0) * (2 if repair else 1),
                    tuple(histories.get(key, ())),
                    link,
                    repair,
                    investigations.pop(key, ()),
                )
            )
        )
    require(len(entries) <= LIMIT and not links and not reports and not investigations)
    disk = (
        db.execute("PRAGMA page_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
    )
    return Inventory(tuple(entries), disk, _version(db), now)


def inventory(root):
    with _transaction(root) as (db, now, _):
        return Inventory((), 0) if db is None else _inventory(db, now)


def _current(db, now, token):
    if db is None:
        raise StorageError("No visual memory here. Refresh the list.")
    current = _inventory(db, now)
    if current.token != token:
        raise StorageError("Visual memory changed. Refresh and check your selection.")
    return current


def _selected(current, key):
    entry = next((e for e in current.entries if e.key == key), None)
    if entry is None:
        raise StorageError("Case no longer available. Refresh the list.")
    return entry


def load(root, token, key):
    with _transaction(root, "view", key) as (db, now, _):
        entry = _selected(_current(db, now, token), key)
        grid, crop = db.execute(
            "SELECT grid,crop FROM fv_visual WHERE identity=?", (key,)
        ).fetchone()
        visual = Visual(entry.info, grid, crop)
        visual.validate()
        return visual


def investigate(root, key, token, finding, *, acknowledged):
    with _transaction(root, root_cause.permission(finding), key) as (db, now, _):
        entry = _selected(_current(db, now, token), key)
        root_cause.record(db, "visual", entry, now, finding, acknowledged=acknowledged)


def reinspect(root, key, token, payload, decision):
    with _transaction(root, "reinspect", key) as (db, now, regions):
        entry = _selected(_current(db, now, token), key)
        require(entry.has_crop)
        grid, crop = db.execute(
            "SELECT grid,crop FROM fv_visual WHERE identity=?", (key,)
        ).fetchone()
        visual = Visual(entry.info, grid, crop)
        visual.validate()
        reinspection.save(db, regions, "visual", now, entry, visual.thumbnail(), payload, decision)


def load_after(root, key, token):
    with _transaction(root, "view", key) as (db, now, regions):
        entry = _selected(_current(db, now, token), key)
        require(entry.repair and entry.has_crop)
        return reinspection.load(db, regions, key, entry.info.crop_size)


def load_grids(root, token, keys):
    """Revalidate the whole selection at one UTC instant. Never fetch crop pixels."""
    with _transaction(root) as (db, now, _):
        current = _current(db, now, token)
        if (
            not keys
            or len(set(keys)) != len(keys)
            or not set(keys).issubset(e.key for e in current.entries)
        ):
            raise StorageError("Check the selected visual cases and refresh the list.")
        marks = ",".join("?" for _ in keys)
        grids = dict(
            db.execute(
                f"SELECT identity,grid FROM fv_visual WHERE identity IN ({marks})", tuple(keys)
            )
        )
        require(len(grids) == len(keys) and all(len(g) == 4096 for g in grids.values()))
        return grids


def follow_up(root, token, key, plan, *, confirmed):
    """First explicit update opts into v2. Failure leaves a v1 store usable."""
    if confirmed is not True:
        raise StorageError("Confirm local follow-up for this case.")
    with _transaction(root, "assign", key) as (db, now, _):
        entry = _selected(_current(db, now, token), key)
        count = len(entry.history)
        error = flow.problem(entry.current, plan, flow.day(now), entry.expires, count)
        if error:
            raise StorageError(error)
        version = _version(db)
        if version % 10 == 1:
            db.execute(_FOLLOW_UP)
            db.execute(f"PRAGMA user_version={version + 1}")
        db.execute(
            "INSERT INTO fv_follow_up VALUES (?,?,?,?,?,?,?,?)",
            (
                key,
                count + 1,
                now,
                plan.state.value,
                plan.team,
                plan.priority,
                plan.due.isoformat(),
                plan.outcome,
            ),
        )
        db.execute("UPDATE fv_visual SET version=? WHERE identity=?", (uuid4().hex, key))


def pin(root, token, key, *, confirmed):
    if confirmed is not True:
        raise StorageError("Confirm reference retention.")
    with _transaction(root, "retain", key) as (db, now, _):
        _selected(_current(db, now, token), key)
        db.execute(
            "UPDATE fv_visual SET pinned=?,version=? WHERE identity=?", (now, uuid4().hex, key)
        )


def remove(root, token, key, *, confirmed):
    """None targets all cases in this exact inventory, never scalar history."""
    if confirmed is not True:
        raise StorageError("Confirm deletion of the selected visual memory scope.")
    with _transaction(root, "delete", key) as (db, now, regions):
        current = _current(db, now, token)
        reinspection.discard(db, regions, key)
        if key is None:
            db.execute("DELETE FROM fv_visual")
        else:
            _selected(current, key)
            db.execute("DELETE FROM fv_visual WHERE identity=?", (key,))
