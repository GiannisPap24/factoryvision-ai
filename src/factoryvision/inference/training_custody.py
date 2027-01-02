"""5K.2.2–6. Compare coded records only. Never accept a path or inspect an archive."""

from collections import Counter
from datetime import UTC, datetime, timedelta

from factoryvision.domain import training_labels as labels
from factoryvision.domain import training_sources as sources
from factoryvision.inference import training_dataset, training_intake

MAX_LINES = 30000
SCHEMA = "fv-training-custody-v1"


def _require(ok):
    if not ok:
        raise ValueError("Invalid custody record.")


def _receipt(record, source, archive_sha256, receipt_sha256, days):
    _require(
        type(record) is dict
        and training_intake._digest(archive_sha256)
        and training_intake._digest(receipt_sha256)
    )
    _require(type(record.get("received_at")) is str and len(record["received_at"]) <= 32)
    received = datetime.fromisoformat(record["received_at"])
    _require(received.tzinfo == UTC and received.year <= 9998)
    size = record.get("bytes")
    _require(type(size) is int and 0 < size <= sources.MAX_ARCHIVE)
    _require(source in sources.RECEIVABLE)
    cr7 = source == sources.CR7
    _require(not cr7 or size == sources.CR7_BYTES)
    compared = record.get("expected_sha256_matched")
    _require(type(compared) is bool and (cr7 or compared))
    expected = {
        "schema": sources.RECEIPT_SCHEMA,
        "retain_days": days,
        "status": "QUARANTINED",
        "received_at": received.isoformat(),
        "bytes": size,
        "sha256": archive_sha256,
        "expected_sha256_matched": compared,
        "publisher_md5_matched": cr7,
        "verified_contents": False,
        "plan": sources.plan(source),
    }
    # Canonical bytes distinguish false from 0, including in the nested plan.
    _require(
        sources.canonical(record) == sources.canonical(expected)
        and sources.fingerprint(expected) == receipt_sha256
    )
    return received


def _pairs(items):
    _require(type(items) is list and len(items) <= 20000)
    pairs = []
    lines = 0
    for item in items:
        _require(type(item) is dict and item.keys() == {"id", "label"})
        number, raw = item["id"], item["label"]
        _require(training_intake._number(number) and type(raw) is str and len(raw) <= 32768)
        lines += max(1, len(raw.splitlines()))
        _require(lines <= MAX_LINES)
        pairs.append((number, raw))
    return pairs


def _summary(source, rows, pairs, receipt_sha256):
    data = training_dataset._assemble(source, rows, pairs, declared=True)
    roles = ("train", "validation")
    classes = labels.vocabulary(source)["classes"]
    issues = Counter()
    counts = {role: dict.fromkeys(classes, 0) for role in roles}
    for row in data["rows"]:
        issues.update(row["issues"])
        if row["assignment"] in roles:
            for annotation in row["annotations"]:
                counts[row["assignment"]][annotation["code"]] += 1
    flags = []
    if not all(data["counts"][role] for role in roles):
        flags.append("missing_role")
    if source == sources.CR7:
        if any(not any(counts[role][code] for role in roles) for code in classes):
            flags.append("missing_class")
        if sum(sum(values.values()) for values in counts.values()) != sources.CR7_BOXES:
            flags.append("box_total")
    elif any(
        count != sources.plan(source)["published_split"][role] // len(classes)
        for role, values in counts.items()
        for count in values.values()
    ):
        flags.append("class_split")
    if data["status"] == "HOLD":
        flags.append("inventory_or_pairs")
    # Keep identifiers, label text and per-image fingerprints out of the report.
    return {
        "mapping_version": labels.VERSION,
        "inventory": data["inventory_check"],
        "counts": data["counts"],
        "annotation_counts": counts,
        "unmatched_annotations": data["pairing"]["unmatched_annotations"],
        "row_issues": dict(issues),
        "flags": flags,
        "review_sha256": sources.fingerprint({"receipt_sha256": receipt_sha256, "review": data}),
    }


def audit(stream, source, archive_sha256, receipt_sha256, days, *, now=None):
    """The custodian supplies an approved window and two separately held comparisons."""
    _require(type(days) is int and 1 <= days <= sources.MAX_RETENTION_DAYS)
    _require(
        source in sources.RECEIVABLE
        and training_intake._digest(archive_sha256)
        and training_intake._digest(receipt_sha256)
    )
    packet = training_intake.read_document(stream)
    _require(
        type(packet) is dict
        and packet.keys() in ({"receipt"}, {"receipt", "inventory", "annotations"})
    )
    result = compare_receipt(packet["receipt"], source, archive_sha256, receipt_sha256, days, now)
    if result["status"] == "REVIEW_REQUIRED" and "inventory" in packet:
        rows = training_intake.inventory_rows(packet["inventory"], source, archive_sha256)
        summary = _summary(source, rows, _pairs(packet["annotations"]), receipt_sha256)
        result["reconciliation"] = summary
        if summary["flags"]:
            result["status"] = "HOLD"
    return result


def compare_receipt(record, source, archive_sha256, receipt_sha256, days, now):
    _require(type(days) is int and 1 <= days <= sources.MAX_RETENTION_DAYS)
    try:
        received = _receipt(record, source, archive_sha256, receipt_sha256, days)
    except RecursionError as exc:
        raise ValueError("Invalid receipt depth.") from exc
    clock = datetime.now(UTC) if now is None else now
    _require(clock.tzinfo == UTC)
    deadline = received + timedelta(days=days)
    status = "REVIEW_REQUIRED"
    if clock < received:
        status = "CLOCK_CONFLICT"
    elif clock >= deadline:
        status = "EXPIRED"
    return {
        "schema": SCHEMA,
        "scope": "declarations_only",
        "source": source,
        "days": days,
        "reviewed_at": clock.isoformat(),
        "deadline": deadline.isoformat(),
        "receipt_matched": True,
        "archive_read": False,
        "verified_contents": False,
        "data_access_granted": False,
        "training_allowed": False,
        "mixing_allowed": False,
        "evaluation_allowed": False,
        "deployment_allowed": False,
        "5f_b_allowed": False,
        "status": status,
    }
