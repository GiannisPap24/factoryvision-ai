"""Bounded CR7 study readiness review. Accept coded declarations on stdin only."""

from factoryvision.domain import scratch_study as study
from factoryvision.domain import training_sources as sources
from factoryvision.inference import training_custody as custody
from factoryvision.inference import training_intake as intake

SCHEMA = "fv-scratch-review-v1"
LIMIT = 4 * 1024**2


def _require(ok):
    if not ok:
        raise ValueError("Invalid study declarations.")


def _rows(items, fields, *, complete=True):
    size = sources.record(sources.CR7).images
    _require(type(items) is list and (len(items) == size if complete else len(items) <= size))
    records = {}
    for item in items:
        _require(type(item) is dict and item.keys() == fields | {"token"})
        token = item["token"]
        _require(intake._digest(token) and token not in records)
        records[token] = item
    return records


def _screen(items):
    rows = _rows(items, {"component", "held", "prior"})
    for row in rows.values():
        _require(intake._digest(row["component"]) and type(row["held"]) is bool)
        _require(row["prior"] in ("A", "B", "held"))
        _require(row["prior"] != "held" or row["held"])
    return rows


def _lineage(items, screen):
    rows = _rows(items, set(study.PROVENANCE))
    _require(rows.keys() == screen.keys())
    for item in rows.values():
        _require(all(item[k] is None or intake._number(item[k]) for k in study.PROVENANCE))
    return rows


def _reviews(items, screen):
    records = _rows(items, {"opinions"}, complete=False)
    reviews = {}
    evidence = set()
    for token, item in records.items():
        _require(token in screen and not screen[token]["held"])
        votes = item["opinions"]
        _require(type(votes) is list and 1 <= len(votes) <= 3)
        reviewers = set()
        for vote in votes:
            _require(type(vote) is dict and vote.keys() == {"reviewer", "verdict", "evidence"})
            _require(vote["verdict"] in study.VERDICTS)
            _require(intake._number(vote["reviewer"]) and vote["reviewer"] not in reviewers)
            _require(intake._number(vote["evidence"]) and vote["evidence"] not in evidence)
            reviewers.add(vote["reviewer"])
            evidence.add(vote["evidence"])
        _require(len(votes) < 3 or votes[0]["verdict"] != votes[1]["verdict"])
        reviews[token] = votes
    return reviews


def _digest(receipt_digest, rows):
    _require(intake._digest(receipt_digest))
    return sources.fingerprint(
        {
            "schema": SCHEMA,
            "receipt_sha256": receipt_digest,
            "protocol_sha256": study.plan()["protocol_sha256"],
            "screen": rows,
        }
    )


def screen_digest(receipt_digest, screen):
    """The custodian must retain this comparison independently before collecting reviews."""
    return _digest(receipt_digest, _screen(screen))


def audit(stream, archive_sha256, receipt_sha256, screen_sha256, days, *, now=None):
    _require(intake._digest(screen_sha256))
    packet = intake.read_document(stream, LIMIT)
    _require(type(packet) is dict)
    _require(packet.keys() == {"schema", "receipt", "screen", "lineage", "reviews"})
    _require(packet["schema"] == SCHEMA)
    result = custody.compare_receipt(
        packet["receipt"], sources.CR7, archive_sha256, receipt_sha256, days, now
    )
    result.update(schema=SCHEMA, protocol_sha256=study.plan()["protocol_sha256"], roles_assigned=0)
    if result["status"] != "REVIEW_REQUIRED":
        return result
    screen = _screen(packet["screen"])
    _require(_digest(receipt_sha256, screen) == screen_sha256)
    lineage = _lineage(packet["lineage"], screen)
    reviews = _reviews(packet["reviews"], screen)
    summary = study.summarize(screen, lineage, reviews)
    result["summary"] = summary
    result["review_sha256"] = sources.fingerprint(
        {"screen_sha256": screen_sha256, "lineage": lineage, "reviews": reviews}
    )
    if (
        summary["withheld_candidates"]
        or summary["pending_external_review"] < study.FRAMES
        or any(summary["missing_lineage_fields"].values())
        or summary["groups_by_issue"].get("conflicting_lots")
    ):
        result["status"] = "HOLD"
    return result
