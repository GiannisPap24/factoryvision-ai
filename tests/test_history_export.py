"""Local timeline queries and scoped exports with fabricated measurements only."""

import csv
import io
import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from test_app import app as app
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_reporting import snapshot
from test_review_app import button

from factoryvision.inference import history_export as export
from factoryvision.inference import inspection_history as h


def rows(files):
    return list(csv.DictReader(io.StringIO(files.csv_bytes.decode("utf8"))))


def seed(root):
    batch = h.from_batch(snapshot())
    metal = h.from_batch(snapshot("metalparts", "metalparts_autoencoder"))
    compare = h.from_batch(snapshot("cashew", "spatial_mean"))
    cases = (
        replace(batch, failed=1, skipped=1),
        replace(metal, rejected=1),
        replace(
            compare, workflow="Compare", measurements=(*compare.measurements, *batch.measurements)
        ),
        replace(batch, workflow="Inspect"),
    )
    result = []
    for i, example in enumerate(cases):
        record = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=i)
        run = replace(
            example, run_id=f"abc{i}" + "0" * 28, recorded=record.isoformat(timespec="microseconds")
        )
        h.append(root, run)
        result.append(run)
    return result


def test_inclusive_utc_boundaries_scope_and_issue_intersection(tmp_path):
    a, b, c, d = seed(tmp_path)
    last = replace(b, run_id="f" * 32, recorded="2026-01-02T23:59:59.999999+00:00")
    h.append(tmp_path, last)
    span = (date(2026, 1, 1), date(2026, 1, 2))
    assert h.browse(tmp_path, dates=span).runs == (last, b, a)
    assert h.browse(tmp_path, dates=(span[0],) * 2).runs == (a,)
    assert h.browse(tmp_path, dates=span, issue="rejected", category="metalparts").runs == (last, b)
    assert h.browse(tmp_path, issue="failed").runs == (a,)
    assert h.browse(tmp_path, issue="skipped").runs == (a,)
    assert h.browse(tmp_path, issue="incomplete").runs == (last, b, a)
    assert not h.browse(tmp_path, workflow="Compare", issue="incomplete").runs
    assert h.browse(tmp_path, prefix=c.run_id).runs == (c,)
    assert h.browse(tmp_path, prefix=d.run_id[:4]).runs == (d,)
    assert h.browse(tmp_path, prefix="ffff", category="cashew").count == 0


@pytest.mark.parametrize(
    "filters",
    [
        {"dates": (date.max, date.min)},
        {"dates": (date.min,)},
        {"dates": (date.min, datetime.now(UTC))},
        {"days": 7, "dates": (date.min, date.max)},
        {"prefix": "abc"},
        {"prefix": "aaaa%"},
        {"prefix": "x" * 33},
        {"prefix": None},
        {"issue": "any"},
        {"days": 7.0},
    ],
)
def test_bad_filters_fail_without_creating_storage(tmp_path, filters):
    with pytest.raises(h.HistoryError):
        h.browse(tmp_path, **filters)
    assert not (tmp_path / h.FILE).parent.exists()


def test_filtered_files_are_consistent_and_exclude_non_scalar_data(tmp_path):
    a, b, c, d = seed(tmp_path)
    page = h.browse(tmp_path, issue="incomplete")
    before = (tmp_path / h.FILE).read_bytes()
    files = export.build(tmp_path, page)
    decoded = json.loads(files.json_bytes)
    assert decoded["schema"] == "inspection-history-v1" and decoded["scope"] == "filtered_runs"
    assert [r["run_id"] for r in decoded["runs"]] == [b.run_id, a.run_id]
    assert files.results == files.runs == 2
    metal, cashew = rows(files)
    assert metal["frozen_threshold"] == metal["research_anomaly_flag"] == ""
    assert decoded["runs"][0]["measurements"][0]["research_anomaly_flag"] is None
    assert cashew["run_failed"] == cashew["run_skipped"] == "1"
    assert cashew["artifact_sha256"] == a.measurements[0].artifact
    assert float(cashew["score"]) == a.measurements[0].score
    for payload in (files.json_bytes, files.csv_bytes):
        for secret in (
            b"private",
            b"filename",
            b"review_note",
            b"data:image",
            b"a" * 64,
            b"b" * 64,
            c.run_id.encode(),
            d.run_id.encode(),
        ):
            assert secret not in payload
    assert (tmp_path / h.FILE).read_bytes() == before
    one = export.build(tmp_path, h.browse(tmp_path), c.run_id)
    assert one.runs == 1 and one.results == 2
    assert len(rows(one)) == 2 and all(r["run_inputs_scored"] == "1" for r in rows(one))
    assert json.loads(one.json_bytes)["scope"] == "selected_run"
    with pytest.raises(h.HistoryError):
        export.build(tmp_path, page, c.run_id)


def test_all_matches_span_pages_and_never_silently_truncate(tmp_path):
    base = h.from_batch(snapshot())
    for i in range(h.EXPORT_LIMIT):
        h.append(tmp_path, replace(base, run_id=f"{i:032x}"))
    last = h.browse(tmp_path, page=9)
    files = export.build(tmp_path, last)
    assert files.runs == h.EXPORT_LIMIT
    assert len({r["run_id"] for r in rows(files)}) == h.EXPORT_LIMIT
    assert rows(files)[-1]["run_id"] == "0" * 32
    h.append(tmp_path, base)
    with pytest.raises(h.HistoryError):
        export.build(tmp_path, last)
    current = h.browse(tmp_path)
    with pytest.raises(h.HistoryError):
        export.build(tmp_path, current)
    assert export.build(tmp_path, current, current.runs[0].run_id).runs == 1


def test_same_size_change_and_stale_confirmation_blocked(tmp_path):
    a, b, c, d = seed(tmp_path)
    old = h.browse(tmp_path)
    with closing(sqlite3.connect(tmp_path / h.FILE)) as db, db:
        db.execute("UPDATE fv_inspections SET run_id=? WHERE run_id=?", ("1" * 32, b.run_id))
    current = h.browse(tmp_path)
    assert current.runs[0] == old.runs[0] == d and current.count == old.count
    assert current.snapshot != old.snapshot
    with pytest.raises(h.HistoryError, match="changed"):
        export.build(tmp_path, old, a.run_id)
    with pytest.raises(h.HistoryError, match="changed"):
        h.remove(tmp_path, snapshot=old.snapshot, run_id=None)
    assert h.browse(tmp_path) == current


def test_export_revalidates_earlier_pages_and_rejects_bad_rows(tmp_path):
    for _ in range(12):
        h.append(tmp_path, h.from_batch(snapshot()))
    page = h.browse(tmp_path)
    with closing(sqlite3.connect(tmp_path / h.FILE)) as db, db:
        db.execute("UPDATE fv_inspections SET details='private damaged value' WHERE rowid=1")
    with pytest.raises(h.HistoryError) as err:
        export.build(tmp_path, page)
    assert "private" not in str(err.value)
    assert export.build(tmp_path, page, page.runs[0].run_id).runs == 1


def select(at, label):
    return next(s for s in at.selectbox if s.label == label)


def test_prepare_change_scope_and_clear_without_saving(app, tmp_path):
    a, b, _, _ = seed(tmp_path)
    at, _ = app
    at.run()
    button(at, "Inspection history").click().run()
    assert not at.exception and not at.get("download_button")
    select(at, "Batch follow-up").set_value("incomplete").run()
    assert not at.exception and not at.error
    radio = next(r for r in at.radio if r.label == "History export scope")
    radio.set_value("All 2 matching runs").run()
    button(at, "Prepare history files").click().run()
    assert [item.label for item in at.get("download_button")] == [
        "Download history CSV",
        "Download history JSON",
    ]
    assert any("2 runs · 2 model results" in c.value for c in at.caption)
    assert not any("Delete all" in option for r in at.radio for option in r.options)
    prefix = next(s for s in at.text_input if s.label == "Run ID starts with")
    prefix.set_value(a.run_id[:4].upper()).run()
    assert not at.get("download_button") and select(at, "Run details").value == a.run_id
    select(at, "Workflow").set_value("Inspect").run()
    assert any("Select Batch" in i.value for i in at.info) and not at.exception
    select(at, "Workflow").set_value(None).run()
    next(s for s in at.text_input if s.label == "Run ID starts with").set_value("abc").run()
    assert any("hexadecimal" in w.value for w in at.warning)
    button(at, "Close history").click().run()
    assert h.browse(tmp_path).count == 4 and not at.exception


def test_custom_date_selection(app, tmp_path):
    a, b, c, d = seed(tmp_path)
    at, _ = app
    at.run()
    button(at, "Inspection history").click().run()
    select(at, "Period").set_value("custom").run()
    assert not at.exception
    first = date(2026, 1, 1)
    at.date_input[0].set_value((first,)).run()
    assert any("Select both dates" in i.value for i in at.info)
    at.date_input[0].set_value((first, first)).run()
    assert not at.exception and select(at, "Run details").value == a.run_id
