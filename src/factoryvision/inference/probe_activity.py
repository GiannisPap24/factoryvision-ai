"""Private, bounded attribution for authenticated synthetic diagnostics only."""

import hashlib
import json
import secrets
import time
from contextlib import ExitStack
from dataclasses import dataclass

from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_archive as archive
from factoryvision.inference import probe_store as store
from factoryvision.inference.capture_probe import CONDITIONS

# Leave space for initial binding and all four possible transitions per slot.
_LIMIT = 2048
REVIEW_DAYS = 90
REVIEW_WARNING = 50
_REVIEWS = _LIMIT - 1 - 4 * 64
_OPERATOR = ("reserved", "dispatched", "cancelling")
_SYSTEM = ("baseline", *store.TERMINAL)
_REVIEW = ("verify", "compare", "review", "inspect")


class Unavailable(store.Unavailable):
    """The account trace cannot be reconciled with the workbench journal."""


@dataclass(frozen=True, repr=False)
class Event:
    number: int
    utc_seconds: int
    account: str
    role: str
    action: str
    slot: int
    pattern: str
    outcome: str
    events: int
    covered: int


@dataclass(frozen=True, repr=False)
class Segment:
    number: int
    through: int
    stamp: int
    account: str


@dataclass(frozen=True, repr=False)
class Plan:
    number: int
    rows: int
    reviews: int
    due: bool
    binding: bytes


@dataclass(frozen=True, repr=False)
class History:
    entries: tuple[Event, ...]
    earlier: int
    segments: tuple[Segment, ...] = ()

    @property
    def archived_through(self):
        return self.segments[-1].through if self.segments else 0

    @property
    def due(self):
        oldest = min(
            (e.utc_seconds for e in self.entries if e.number > self.archived_through), default=None
        )
        return _due(self.reviews_left, oldest)

    @property
    def reviews_left(self):
        return _REVIEWS - sum(
            e.action in _REVIEW and e.number > self.archived_through for e in self.entries
        )


def _check(ok):
    if not ok:
        raise accounts.Denied()


def _actor(seed, alias):
    return hashlib.sha256(seed + alias.encode("ascii")).digest()


def _fields(row):
    n, stamp, actor, action, slot, pattern, result, events, covered, snapshot = row
    return (n, stamp, actor.hex(), action, slot, pattern, result, events, covered, snapshot.hex())


def _chain(previous, row):
    values = _fields(row)
    return hashlib.sha256(
        previous + json.dumps(values, separators=(",", ":")).encode("ascii")
    ).digest()


def _initialize(db):
    seed = secrets.token_bytes(32)
    for sql in accounts.ACTIVITY_SCHEMA:
        db.execute(sql)
    db.execute("INSERT INTO activity_head VALUES (?,0,?)", (seed, seed))
    db.execute("PRAGMA user_version=1")


def _version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


class _Trace:
    """Common replay checks for local and portable activity rows."""

    def __init__(self, seed, users):
        self.seed = seed
        self.aliases = {_actor(self.seed, a): a for (a,) in users}
        self.bound = b""
        self.entries = []
        self.earlier = 0
        self.reviews = 0
        self.segments = []

    def _accept(self, row):
        n, stamp, actor, action, slot, pattern, result, events, covered, snapshot = row
        _check(n == len(self.entries) + 1 and 0 < stamp < 253402300800 and 0 <= slot <= 64)
        _check(0 <= covered <= events <= 256 and len(snapshot) in (0, 32))
        if action in _SYSTEM:
            _check(actor == b"")
            alias, role = "", "system"
        else:
            _check(actor in self.aliases and action in _OPERATOR + _REVIEW)
            alias = self.aliases[actor]
            role = "operator" if action in _OPERATOR else "supervisor"
        if action in _REVIEW:
            self.reviews += 1
            _check(self.reviews <= _REVIEWS and not pattern)
            _check(result in ("consistent", "unresolved", "unverified", "read", "empty"))
            if snapshot and not self.bound:
                # A successful review can be the first evidence of a phase 15
                # journal. Anchor those slots without assigning an operator.
                self.bound = snapshot
                self.earlier = slot
        else:
            _check(snapshot and not result and not events)
            if action == "baseline":
                _check(not self.bound and not pattern)
                self.earlier = slot
            else:
                _check(self.bound and slot and pattern in CONDITIONS)
            self.bound = snapshot
        self.entries.append(
            Event(n, stamp, alias, role, action, slot, pattern, result, events, covered)
        )


class _Book(_Trace):
    """Check all rows before appending or showing even one account."""

    def __init__(self, db, root, *, collect=None):
        self.db = db
        if not _version(db):
            _initialize(db)
        meta = db.execute("SELECT * FROM activity_head").fetchmany(2)
        _check(len(meta) == 1)
        self.seed, self.total, self.head = meta[0]
        _check(
            len(self.seed) == len(self.head) == 32
            and 0 <= self.total <= _LIMIT * (1 + archive.MAX_FILES)
        )
        users = db.execute("SELECT alias FROM accounts").fetchmany(accounts.MAX_ACCOUNTS + 1)
        _check(
            len(users) <= accounts.MAX_ACCOUNTS and all(accounts.valid_alias(a) for (a,) in users)
        )
        super().__init__(self.seed, users)
        self.active = []
        digest = self.seed
        if _version(db) == 2:
            folder = archive.directory(root)
            receipts = db.execute("SELECT * FROM activity_archives ORDER BY number").fetchmany(
                archive.MAX_FILES + 1
            )
            _check(1 <= len(receipts) <= archive.MAX_FILES)
            for number, receipt in enumerate(receipts, 1):
                index, through, head, stamp, actor, _ = receipt
                _check(index == number and actor in self.aliases and 0 < stamp < 253402300800)
                _check(len(self.entries) < through <= self.total)
                for row in archive.load(folder, self.seed, receipt):
                    self._accept(row)
                    if collect is not None:
                        collect.append(row)
                    digest = _chain(digest, row)
                _check(len(self.entries) == through and digest == head)
                self.segments.append(Segment(number, through, stamp, self.aliases[actor]))
                self.reviews = 0
        self.offset = len(self.entries)
        _check(self.total - self.offset <= _LIMIT)
        for row in db.execute("SELECT * FROM activity_v1 ORDER BY seq"):
            self.active.append(row)
            if collect is not None:
                collect.append(row)
            _check(len(self.entries) < self.total)
            self._accept(row)
            digest = _chain(digest, row)
        _check(len(self.entries) == self.total and digest == self.head)

    def append(
        self, action, *, alias="", slot=0, pattern="", result="", events=0, covered=0, snapshot=b""
    ):
        _check(self.total - self.offset < _LIMIT)
        actor = _actor(self.seed, alias) if alias else b""
        row = (
            self.total + 1,
            int(time.time()),
            actor,
            action,
            slot,
            pattern,
            result,
            events,
            covered,
            snapshot,
        )
        self._accept(row)
        self.db.execute("INSERT INTO activity_v1 VALUES (?,?,?,?,?,?,?,?,?,?)", row)
        self.db.execute(
            "UPDATE activity_head SET total=?,head=?", (self.total + 1, _chain(self.head, row))
        )


def _account(db, root, session, role):
    user = accounts._grant(db, root, session)
    _check(user.role == role)
    return user.alias


class Recorder:
    """Hold the original request lock before taking the private account transaction."""

    def __init__(self, root, session, ledger):
        self.root, self.session, self.ledger = root, session, ledger
        with accounts._database(root, write=True) as db:
            _account(db, root, session, "operator")
            book = _Book(db, root)
            if not book.bound:
                # Commit the baseline separately: even a first interrupted append
                # must never cause the next open to adopt an untraced transition.
                book.append("baseline", slot=len(ledger.records), snapshot=ledger.digest)
            else:
                _check(book.bound == ledger.digest)

    def save(self, record):
        ledger = self.ledger
        try:
            with accounts._database(self.root, write=True) as db:
                book = _Book(db, self.root)
                _check(book.bound == ledger.digest)
                alias = ""
                if record.state in _OPERATOR:
                    alias = _account(db, self.root, self.session, "operator")
                # Terminal accounting belongs to the worker, even after sign-out.
                ledger.save(record)
                book.append(
                    record.state,
                    alias=alias,
                    slot=record.slot,
                    pattern=record.condition,
                    snapshot=ledger.digest,
                )
        except accounts.Denied:
            # The journal may already have committed. A missing activity commit
            # leaves the old head in place and blocks later writes and attribution.
            ledger.available = False
            raise Unavailable() from None


def record_review(root, session, action, result, *, count=0, events=0, covered=0, snapshot=b""):
    """Never accept a client-supplied actor, role, name or free-form reason."""
    _check(action in _REVIEW)
    with accounts._database(root, write=True) as db:
        alias = _account(db, root, session, "supervisor")
        book = _Book(db, root)
        book.append(
            action,
            alias=alias,
            slot=count,
            result=result,
            events=events,
            covered=covered,
            snapshot=snapshot,
        )


def history(root, session, *, snapshot, count):
    """Supervisor-only point-in-time view. The caller supplies verified store state."""
    with accounts._database(root) as db:
        _account(db, root, session, "supervisor")
        if not _version(db):
            return History((), count)
        book = _Book(db, root)
        _validate(book, snapshot, count)
        return History(
            tuple(e for e in book.entries if e.action != "baseline"),
            book.earlier if book.bound else count,
            tuple(book.segments),
        )


def _validate(book, snapshot, count):
    _check(not book.bound or book.bound == snapshot)
    earlier = book.earlier if book.bound else count
    _check(earlier + sum(e.action == "reserved" for e in book.entries) == count)


def _due(left, oldest):
    return left <= REVIEW_WARNING or (
        oldest is not None and time.time() - oldest >= REVIEW_DAYS * 86400
    )


def _plan(book, folder, snapshot):
    number = len(book.segments) + 1
    _check(number <= archive.MAX_FILES and not archive.target(folder, number).exists())
    oldest = min((row[1] for row in book.active if row[3] != "baseline"), default=None)
    due = _due(_REVIEWS - book.reviews, oldest)
    binding = hashlib.sha256(book.head + archive.destination(folder) + snapshot).digest()
    return Plan(number, len(book.active) if oldest else 0, book.reviews, due, binding)


def rotate(root, session, *, snapshot, count, confirm=None):
    """Preview or explicitly move one complete live segment. Return no user rows."""
    with ExitStack() as held, accounts._database(root, write=confirm is not None) as db:
        alias = _account(db, root, session, "administrator")
        folder = archive.directory(root)
        if not _version(db):
            _check(confirm is None)
            return Plan(1, 0, 0, False, b"")
        book = _Book(db, root)
        _validate(book, snapshot, count)
        plan = _plan(book, folder, snapshot)
        if confirm is None:
            return plan
        _check(type(confirm) is Plan and confirm == plan and plan.rows > 0)
        receipt = (plan.number, book.total, book.head, int(time.time()), _actor(book.seed, alias))
        file_hash = archive.write(
            held, folder, book.seed, receipt, [_fields(row) for row in book.active]
        )
        _check(_account(db, root, session, "administrator") == alias)
        if _version(db) == 1:
            db.execute(accounts.ARCHIVE_SCHEMA)
            db.execute("PRAGMA user_version=2")
        db.execute("INSERT INTO activity_archives VALUES (?,?,?,?,?,?)", (*receipt, file_hash))
        removed = db.execute(
            "DELETE FROM activity_v1 WHERE seq>? AND seq<=?", (book.offset, book.total)
        )
        _check(removed.rowcount == plan.rows)
        # Re-read through the same chain validation as the supervisor before commit.
        reopened = _Book(db, root)
        _check(reopened.entries == book.entries and not reopened.active)
        _check(_account(db, root, session, "administrator") == alias)
        return plan
