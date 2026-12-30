"""Opt-in production identity, separate from model evidence and execution IDs."""

import re
from dataclasses import astuple, dataclass

from factoryvision.inference import inspection_access as access
from factoryvision.inference.probe_accounts import valid_alias

METHODS = ("Manual", "QR", "Barcode")
FIELDS = ("product", "lot", "serial", "line", "shift", "station", "view")
FORMAT = "FV1|product|lot|serial|line|shift|station|view"
SINGLE = "Image 001"
PAGE = 100


class InvalidTrace(ValueError):
    """Fixed diagnostics. Never echo an untrusted scan."""


def code(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}", value):
        raise InvalidTrace(
            "Use 1–32 ASCII letters, digits, dots, hyphens or underscores. Start alphanumeric."
        )
    return value


@dataclass(frozen=True)
class Trace:
    product: str
    lot: str
    serial: str
    line: str
    shift: str
    station: str
    view: str
    method: str = "Manual"

    def __post_init__(self):
        self.validate()

    def validate(self):
        if type(self.method) is not str or self.method not in METHODS:
            raise InvalidTrace("Select an input method.")
        for name in FIELDS:
            code(getattr(self, name))

    @property
    def item(self):
        return self.product, self.lot, self.serial


def scan(text, method, *, context=None):
    """Keyboard scanners supply decoded text. Never interpret links or run commands."""
    if type(text) is str and len(text) <= 234:
        parts = text.split("|")
        if (
            method in ("QR", "Barcode")
            and len(parts) == 8
            and parts[0] == "FV1"
            and context is None
        ):
            return Trace(*parts[1:], method)
        if method == "Barcode" and len(parts) == 1 and type(context) is tuple and len(context) == 6:
            product, lot, line, shift, station, view = context
            return Trace(product, lot, code(text), line, shift, station, view, method)
    raise InvalidTrace("Check the selected scanner format and every field.")


@dataclass(frozen=True)
class Link:
    trace: Trace
    operator: str | None


def validate(links, images):
    if type(links) is not dict or set(links) != set(images):
        raise InvalidTrace("Match each inspected input to its own production code.")
    for trace in links.values():
        if type(trace) is not Trace:
            raise InvalidTrace("Invalid production identity.")
        trace.validate()


# Trace data lives in the same transaction, encryption and retention scope as its parent.
# Legacy schemas stay byte-compatible until an explicit traced save upgrades the store.
_PARENTS = {
    "manual": "manual_cases(id)",
    "visual": "fv_visual(identity)",
    "history": "fv_inspections(run_id)",
}
_INDEX = """CREATE INDEX fv_product_lookup ON fv_trace(lot,product,serial)"""
_COLUMNS = "parent,image,product,lot,serial,line,shift,station,view,method,operator"


def _schema(kind):
    return f"""CREATE TABLE fv_trace (
    parent TEXT NOT NULL REFERENCES {_PARENTS[kind]} ON DELETE CASCADE,
    image TEXT NOT NULL, product TEXT NOT NULL, lot TEXT NOT NULL, serial TEXT NOT NULL,
    line TEXT NOT NULL, shift TEXT NOT NULL, station TEXT NOT NULL, view TEXT NOT NULL,
    method TEXT NOT NULL, operator TEXT, PRIMARY KEY(parent,image)
) STRICT"""


def version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def case_version(db):
    """The hundreds digit is independent of trace, repair and follow-up."""
    return version(db) % 100


def check_schema(db, kind, base):
    expected = list(base)
    if case_version(db) >= 10:
        expected.extend((_schema(kind), _INDEX))
    actual = db.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL").fetchmany(
        len(expected) + 1
    )
    return (
        len(actual) == len(expected)
        and {row[0] for row in actual} == set(expected)
        and db.execute("PRAGMA foreign_keys").fetchone() == (1,)
    )


def attach(db, kind, key, links):
    if not links:
        return
    old = version(db)
    if case_version(db) < 10:
        db.execute(_schema(kind))
        db.execute(_INDEX)
        db.execute(f"PRAGMA user_version={old + 10}")
    db.executemany(
        "INSERT INTO fv_trace VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ((key, image, *astuple(trace), access.actor()) for image, trace in links.items()),
    )


def _link(values):
    *parts, operator = values
    if not (valid_alias(operator) if access.attributed_rows() else operator is None):
        raise InvalidTrace("Invalid production record.")
    return Link(Trace(*parts), operator)


def for_parent(db, key):
    if db is None or case_version(db) < 10:
        return {}
    rows = db.execute(
        f"SELECT {_COLUMNS} FROM fv_trace WHERE parent=? ORDER BY image", (key,)
    ).fetchmany(21)
    if len(rows) > 20:
        raise InvalidTrace("Too many production records.")
    return {image: _link(data) for _, image, *data in rows}


def for_cases(db, limit):
    if case_version(db) < 10:
        return {}
    links = {}
    for key, image, *values in db.execute(f"SELECT {_COLUMNS} FROM fv_trace LIMIT ?", (limit + 1,)):
        if len(links) >= limit:
            raise InvalidTrace("Invalid case link.")
        links[key, image] = _link(values)
    return links


@dataclass(frozen=True)
class Query:
    product: str = ""
    lot: str = ""
    serial: str = ""

    def __post_init__(self):
        if not any(self.values()):
            raise InvalidTrace("Enter a product code, production lot or serial number.")
        for value in self.values():
            if value != "":
                code(value)

    def values(self):
        return self.product, self.lot, self.serial

    def matches(self, production):
        return production is not None and all(
            not want or want == got
            for want, got in zip(self.values(), production.trace.item, strict=True)
        )


@dataclass(frozen=True)
class Record:
    saved: str
    source: str
    reference: str
    image: str
    detail: str
    production: Link
