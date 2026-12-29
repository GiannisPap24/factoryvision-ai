"""Explicit exports of bounded, already validated scalar inspection history."""

import csv
import io
import json
from dataclasses import dataclass

from factoryvision.inference import inspection_history as history
from factoryvision.inference.reporting import spreadsheet_cell

SCHEMA = "inspection-history-v1"
NOTICE = "Stored research readings only. Flags cannot establish product quality."


@dataclass(frozen=True)
class Export:
    runs: int
    results: int
    json_bytes: bytes
    csv_bytes: bytes


def _text(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return spreadsheet_cell(str(value))


def build(root, page, run_id=None) -> Export:
    """One run in JSON, one result per CSV row. Repeat context on detached rows."""
    runs = history.export_selection(root, page, run_id)
    scope = "selected_run" if run_id is not None else "filtered_runs"
    meta = {"schema": SCHEMA, "scope": scope, "notice": NOTICE}
    document = {**meta, "runs": []}
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    results = 0
    for run in runs:
        context = {
            "run_id": run.run_id,
            "recorded_utc": run.recorded,
            "category": run.category,
            "workflow": run.workflow,
            "run_inputs_scored": run.inputs,
            "run_rejected": run.rejected,
            "run_failed": run.failed,
            "run_skipped": run.skipped,
        }
        items = []
        for m in run.measurements:
            item = {
                "image_id": m.image_id,
                "model_id": m.model_id,
                "artifact_sha256": m.artifact,
                "score": m.score,
                "frozen_threshold": m.threshold,
                "research_anomaly_flag": m.flag,
                "inference_ms": m.inference_ms,
            }
            items.append(item)
            fields = {**meta, **context, **item}
            if not results:
                writer.writerow(fields)
            writer.writerow(_text(value) for value in fields.values())
            results += 1
        document["runs"].append({**context, "measurements": items})
    return Export(
        len(runs),
        results,
        json.dumps(document, indent=2, allow_nan=False).encode("utf-8"),
        buffer.getvalue().encode("utf-8"),
    )
