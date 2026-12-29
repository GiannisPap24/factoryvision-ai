"""Score neighbours from validated scalar history or owner-selected review exports."""

import json
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from factoryvision.inference import review

MAX_FILES = 10
MAX_BYTES = 1024 * 1024
TOTAL_BYTES = 4 * MAX_BYTES


class MemoryInvalid(ValueError):
    """Reject the entire selection without disclosing file contents."""


class DuplicateReview(MemoryInvalid):
    """Multiple exports of one inspection cannot be treated as separate results."""


@dataclass(frozen=True, slots=True)
class Reading:
    identity: str
    time: str | None
    image: str
    category: str
    model: str
    artifact: str
    score: float
    threshold: float | None
    flag: bool | None
    workflow: str | None = None
    decision: review.Decision | None = None
    revision: int = 0

    @property
    def method(self):
        return self.category, self.model, self.artifact, self.threshold


def saved(runs):
    """Use only the validated history snapshot. History IDs are unrelated to review IDs."""
    return tuple(
        Reading(
            run.run_id,
            run.recorded,
            m.image_id,
            run.category,
            m.model_id,
            m.artifact,
            m.score,
            m.threshold,
            m.flag,
            workflow=run.workflow,
        )
        for run in runs
        for m in run.measurements
    )


def observation(record, *, opened=None):
    """Discard notes, even for the current review. Never copy a source or a revision log."""
    e = record.evidence
    if e.origin != "research_inference":
        raise MemoryInvalid
    return Reading(
        e.inspection_id,
        opened or record.reviewed_at_utc,
        e.image_id,
        e.category,
        e.model_id,
        e.artifact_sha256,
        e.score,
        e.threshold,
        e.research_flag,
        decision=record.decision,
        revision=len(record.history),
    )


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise MemoryInvalid
    return result


def _record(row):
    events = row["history"]
    if type(events) is not list or len(events) > review.MAX_REVISIONS:
        raise MemoryInvalid
    evidence = review.Evidence(**row["evidence"])
    history = tuple(
        review.Observation(
            review.Decision(event["decision"]), event["comment"], event["reviewed_at_utc"]
        )
        for event in events
    )
    return review.ReviewRecord(evidence, history)


def _document(data):
    raw = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    rows = raw["records"]
    if type(rows) is not list or not 1 <= len(rows) <= 20:
        raise MemoryInvalid
    records = tuple(_record(row) for row in rows)
    # Rebuild all derived fields, identifiers, provenance and revisions. Compare JSON
    # types as well as values (e.g. True == 1 in Python). Accept reordered fields.
    expected = review.document(records)
    if json.dumps(raw, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True):
        raise MemoryInvalid
    # Human Review exports contain one image with distinct methods, or one batch
    # method with ordered and possibly non-contiguous successful input ordinals.
    images = [r.evidence.image_id for r in records]
    if set(images) != {"Image 001"} and (
        len({r.evidence.model_id for r in records}) != 1 or images != sorted(set(images))
    ):
        raise MemoryInvalid
    return tuple(observation(r) for r in records)


def check_sizes(sizes):
    if (
        not 1 <= len(sizes) <= MAX_FILES
        or any(not 0 < n <= MAX_BYTES for n in sizes)
        or sum(sizes) > TOTAL_BYTES
    ):
        raise MemoryInvalid


def read_reviews(files):
    """Validate all files before offering any row. Duplicate IDs may be stale revisions."""
    check_sizes([len(data) for data in files])
    groups = {}
    for data in files:
        try:
            rows = _document(data)
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError) as exc:
            raise MemoryInvalid from exc
        identity = rows[0].identity
        if identity in groups:
            raise DuplicateReview
        groups[identity] = rows
    return tuple(item for group in groups.values() for item in group)


@dataclass(frozen=True, slots=True)
class Match:
    reading: Reading
    gap: Fraction
    ties: int


@dataclass(frozen=True, slots=True)
class Search:
    matches: tuple[Match, ...]
    excluded: dict[str, int]


def nearest(query, candidates, *, follow_up=False):
    """Rank one per earlier ID, using decimal score text for exact, reproducible ties."""
    if not query.time:
        raise MemoryInvalid
    omitted = Counter()
    groups = {}
    target = Fraction(str(query.score))
    for item in candidates:
        # Never combine file review times with run save times.
        if (item.workflow is None) != (query.workflow is None):
            raise MemoryInvalid
        if item.identity == query.identity:
            omitted["Same ID"] += 1
        elif not item.time or item.decision == review.Decision.NOT_REVIEWED:
            omitted["Pending"] += 1
        elif item.time >= query.time:
            omitted["Same time or later"] += 1
        elif item.method != query.method:
            omitted["Different setup"] += 1
        elif follow_up and item.decision != review.Decision.NEEDS_FURTHER_REVIEW:
            omitted["Other decision"] += 1
        else:
            groups.setdefault(item.identity, []).append(item)

    hits = []
    for group in groups.values():
        gaps = [(abs(Fraction(str(item.score)) - target), item) for item in group]
        gap = min(d for d, _ in gaps)
        tied = [item for d, item in gaps if d == gap]
        # IDs, times and ordinal break ties only. Decisions never affect distance.
        winner = min(tied, key=lambda x: x.image)
        hits.append(Match(winner, gap, len(tied)))
        if len(group) > 1:
            omitted["Other inputs under the same ID"] += len(group) - 1
    hits.sort(key=lambda hit: hit.reading.identity)
    hits.sort(key=lambda hit: hit.reading.time, reverse=True)
    hits.sort(key=lambda hit: hit.gap)
    return Search(tuple(hits), dict(omitted))
