"""An isolated inspection session for one or two committed, independent crop readings."""

from dataclasses import dataclass, field
from uuid import uuid4

from PIL import Image

from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as manual
from factoryvision.inference import visual_store as store
from factoryvision.inference.probe_accounts import valid_alias


@dataclass(frozen=True)
class Answer:
    actor: str
    stamp: int
    observation: manual.Observation


@dataclass(frozen=True)
class _Review:
    requester: str
    requested: int
    required: int
    answers: tuple[Answer, ...] = ()
    identifier: str = ""

    @property
    def complete(self):
        return len(self.answers) == self.required


@dataclass(frozen=True)
class Offer:
    token: str = field(repr=False)
    identifier: str = field(repr=False)
    region: Image.Image = field(repr=False)


@dataclass(frozen=True)
class Result:
    outcome: str
    answers: tuple[Answer, ...]
    needs_two: bool


@dataclass(frozen=True)
class Reveal:
    model: str
    score: float
    flag: bool | None
    observations: tuple[manual.Observation, ...]


MATCH = "Exact agreement"
SEVERITY = "Severity differs"
DIFFERENT = "Defect type differs"
UNCERTAIN = "Inconclusive"
SINGLE = "Single observation"
PENDING = "Awaiting review"
CLOSED = "Review window closed"


def _check(ok):
    if not ok:
        raise store.StorageError(
            "Blind review unavailable. Check the current selection and permissions."
        )


def _records(db, view):
    if view.schema_version < 1000:
        return {}
    entries = {e.key: e for e in view.entries}
    reviews = {}
    for key, index, stamp, alias, required, defect, severity, receipt in db.execute(
        "SELECT parent,position,stamp,actor,required,defect,severity,receipt FROM fv_blind "
        "ORDER BY parent,position LIMIT ?",
        (store.LIMIT * 3 + 1,),
    ):
        _check(key in entries and valid_alias(alias) and required in (1, 2))
        e = entries[key]
        _check(e.production and e.saved <= stamp <= view.as_of and stamp < e.photo_until)
        _check(
            type(receipt) is str
            and len(receipt) == 32
            and all(n in "0123456789abcdef" for n in receipt)
        )
        if index == 0:
            _check(defect is None and severity is None)
            reviews[key] = _Review(alias, stamp, required, identifier=receipt)
            continue
        review = reviews.get(key)
        _check(
            review and review.required == required and index == len(review.answers) + 1 <= required
        )
        _check(alias not in (e.production.operator, review.requester))
        _check(stamp >= (review.answers[-1].stamp if review.answers else review.requested))
        observation = manual.Observation(defect, severity)
        observation.validate()
        reviews[key] = _Review(
            review.requester,
            review.requested,
            required,
            (*review.answers, Answer(alias, stamp, observation)),
            review.identifier,
        )
    return reviews


def _append(db, entry, position, stamp, required, obs=None):
    receipt = uuid4().hex
    db.execute(
        "INSERT INTO fv_blind VALUES (?,?,?,?,?,?,?,?)",
        (
            entry.key,
            position,
            stamp,
            access.actor(),
            required,
            obs.defect if obs else None,
            obs.severity if obs else None,
            receipt,
        ),
    )
    version = uuid4().hex
    db.execute("UPDATE fv_visual SET version=? WHERE identity=?", (version, entry.key))
    return receipt


def request(root, key, token, *, paired, permitted):
    access.check(access.actor() and not access.blind_session())
    with store._transaction(root, "blind_request", key) as (db, now, _):
        view = store._current(db, now, token)
        entry = store._selected(view, key)
        _check(type(paired) is bool and permitted is True and entry.production and entry.has_crop)
        _check(key not in _records(db, view))
        if view.schema_version < 1000:
            db.execute(store._BLIND)
            db.execute(f"PRAGMA user_version={view.schema_version + 1000}")
        _append(db, entry, 0, now, 2 if paired else 1)


def _seen(entries, reviews, regions):
    # Exclude known prior involvement, even for another view of the same item.
    actor = access.actor()
    parts, items = set(), set()
    for e in entries:
        review = reviews.get(e.key)
        if (
            (e.production and actor == e.production.operator)
            or (e.repair and actor == e.repair.author)
            or any(r.actor == actor for r in e.causes)
            or (
                review
                and (review.requester == actor or any(a.actor == actor for a in review.answers))
            )
        ):
            parts.add(e.info.part)
            if e.production:
                items.add(e.production.trace.item)
    links = {(e.info.part, e.production.trace.item) for e in entries if e.production}
    items.update(regions.exclusions({item for _, item in links}))
    # A second view can bridge an anonymous part number and a production code.
    # Propagate known exposure across those links regardless of insertion order.
    while True:
        size = len(parts) + len(items)
        parts.update(part for part, item in links if item in items)
        items.update(item for part, item in links if part in parts)
        if size == len(parts) + len(items):
            return parts, items


def _candidates(view, reviews, regions):
    if not any(not review.complete for review in reviews.values()):
        return
    parts, items = _seen(view.entries, reviews, regions)
    for entry in view.entries:
        review = reviews.get(entry.key)
        if (
            review
            and not review.complete
            and entry.has_crop
            and entry.info.part not in parts
            and entry.production.trace.item not in items
        ):
            yield entry


def offer(root, skipped=()):
    """Expose just opaque routing identifiers and the unannotated crop."""
    access.check(access.blind_session())
    with store._transaction(root, "blind_next") as (db, now, regions):
        if db is None:
            return None
        view = store._inventory(db, now)
        reviews = _records(db, view)
        candidates = (
            e
            for e in _candidates(view, reviews, regions)
            if reviews[e.key].identifier not in skipped
        )
        entry = min(candidates, key=lambda e: (reviews[e.key].requested, e.key), default=None)
        if entry is None:
            return None
        (crop,) = db.execute("SELECT crop FROM fv_visual WHERE identity=?", (entry.key,)).fetchone()
        return Offer(
            entry.version,
            reviews[entry.key].identifier,
            Image.frombytes("RGB", entry.info.crop_size, crop),
        )


def commit(root, token, observation, *, unexposed, confirmed):
    access.check(access.blind_session())
    with store._transaction(root, "blind_commit", token) as (db, now, regions):
        _check(db is not None and type(token) is str)
        _check(type(observation) is manual.Observation and unexposed is True and confirmed is True)
        observation.validate()
        view = store._inventory(db, now)
        reviews = _records(db, view)
        entry = next((e for e in _candidates(view, reviews, regions) if e.version == token), None)
        _check(entry)
        review = reviews[entry.key]
        return _append(db, entry, len(review.answers) + 1, now, review.required, observation)


def reveal(root, receipt):
    """Separate transaction. No model or peer observation before the last commitment."""
    access.check(access.blind_session() and type(receipt) is str)
    with store._transaction(root, "blind_reveal", receipt) as (db, now, _):
        _check(db is not None)
        view = store._inventory(db, now)
        reviews = _records(db, view)
        _check(reviews)
        row = db.execute(
            "SELECT parent FROM fv_blind WHERE position>0 AND receipt=? AND actor=?",
            (receipt, access.actor()),
        ).fetchone()
        _check(row)
        entry = next((e for e in view.entries if e.key == row[0]), None)
        _check(entry and entry.key in reviews)
        review = reviews[entry.key]
        _check(any(a.actor == access.actor() for a in review.answers))
        if not review.complete:
            return None
        e = entry.info.evidence
        return Reveal(
            e.model_id, e.score, e.research_flag, tuple(a.observation for a in review.answers)
        )


def _outcome(review, live):
    if not review.complete:
        return PENDING if live else CLOSED
    if review.required == 1:
        return SINGLE
    first, second = (r.observation for r in review.answers)
    if manual.UNCERTAIN in (first.defect, second.defect):
        return UNCERTAIN
    if first.defect != second.defect:
        return DIFFERENT
    if "Undetermined" in (first.severity, second.severity):
        return UNCERTAIN
    return MATCH if first == second else SEVERITY


def results(root, token=None):
    access.check(access.actor() and not access.blind_session())
    with store._transaction(root, "blind_results") as (db, now, _):
        if db is None:
            return {}
        view = store._inventory(db, now)
        _check(token is None or view.token == token)
        reviews = _records(db, view)
        return {
            entry.key: Result(
                _outcome(review, entry.has_crop),
                review.answers if review.complete else (),
                review.required == 2,
            )
            for entry in view.entries
            if (review := reviews.get(entry.key))
        }
