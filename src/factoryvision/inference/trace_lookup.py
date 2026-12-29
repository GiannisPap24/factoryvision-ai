"""An on-demand list of surviving records. No production index outlives its source."""

from datetime import UTC, datetime, timedelta

from factoryvision.inference import inspection_history, manual_store, root_cause, visual_store
from factoryvision.inference.traceability import PAGE, Query, Record


def _utc(stamp):
    return (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=stamp)).isoformat(
        timespec="microseconds"
    )


def _repair(entry):
    if entry.repair:
        return f" · Reinspection · {entry.repair.action} · {entry.repair.conclusion}"
    return ""


def find(root, query: Query):
    records = inspection_history.find_production(root, query)
    for case in manual_store.cases(root):
        if query.matches(case.production):
            records.append(
                Record(
                    _utc(case.saved),
                    "Manual",
                    case.key,
                    case.source,
                    f"{case.first.defect} · {case.first.severity} · {case.status}"
                    + _repair(case)
                    + root_cause.summary(case),
                    case.production,
                )
            )
    for entry in visual_store.inventory(root).entries:
        if query.matches(entry.production):
            records.append(
                Record(
                    _utc(entry.saved),
                    "Visual case",
                    entry.key,
                    entry.info.evidence.image_id,
                    entry.info.tag + _repair(entry) + root_cause.summary(entry),
                    entry.production,
                )
            )
    records.sort(key=lambda r: (r.saved, r.reference, r.image), reverse=True)
    return tuple(records[:PAGE]), len(records) > PAGE
