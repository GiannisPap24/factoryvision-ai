"""5L contract tests. Each history belongs to a temporary directory, with invented scores."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from test_reporting import snapshot

from factoryvision.inference import inspection_history as h
from factoryvision.inference.batch import BatchRow


def test_read_does_not_create_and_fresh_process_reopens(tmp_path):
    import subprocess
    import sys

    assert h.browse(tmp_path) == h.Page()
    assert not any(day.inputs for day in h.week(tmp_path))
    assert not (tmp_path / h.FILE).parent.exists()
    batch = snapshot()
    run = h.from_batch(batch)
    h.append(tmp_path, run)
    h.append(tmp_path, run)
    assert h.browse(tmp_path).runs == (run,)
    check = """from factoryvision.inference.inspection_history import browse
import sys
page=browse(sys.argv[1])
assert page.count == 1 and page.runs[0].run_id==sys.argv[2]
assert page.runs[0].measurements[0].score==0.12345678901234567
"""
    subprocess.run([sys.executable, "-B", "-c", check, str(tmp_path), run.run_id], check=True)
    raw = (tmp_path / h.FILE).read_bytes()
    for secret in (b"private ignored", b"a" * 64, b"b" * 64, b"PNG", b"review_note"):
        assert secret not in raw
    with pytest.raises(h.HistoryError):
        h.append(tmp_path, replace(run, workflow="Inspect"))
    assert h.browse(tmp_path).runs == (run,)


def test_utc_week_matches_reports_across_year_and_missing_dates(tmp_path, monkeypatch):
    class Frozen(datetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, 1, 2, 22, tzinfo=tz)

    monkeypatch.setattr(h, "datetime", Frozen)
    batch = snapshot()
    second = replace(batch.rows[0], image_id="Image 002")
    h.append(tmp_path, h.from_batch(replace(batch, rows=(*batch.rows, second), elapsed_ms=8.0)))
    for day in ("2025-12-26", "2025-12-27", "2026-01-02", "2026-01-03"):
        run = replace(h.from_batch(snapshot()), recorded=f"{day}T00:00:00.000000+00:00")
        h.append(tmp_path, run)
    days = h.week(tmp_path)
    assert [day.inputs for day in days] == [1, 0, 0, 0, 0, 0, 3]
    assert sum(day.runs for day in days) == h.browse(tmp_path, days=7).count == 3
    assert h.browse(tmp_path, days=7).inputs == 4
    assert h.browse(tmp_path).count == 5


def test_batch_gaps_counts_and_no_success(tmp_path):
    batch = snapshot()
    rejected = BatchRow("Image 001", "c" * 64, "rejected", error="private details")
    assert h.from_batch(replace(batch, rows=(rejected,))) is None
    good = replace(batch.rows[0], image_id="Image 002")
    run = h.from_batch(replace(batch, rows=(rejected, good)))
    h.append(tmp_path, run)
    saved = h.browse(tmp_path).runs[0]
    assert (
        saved.inputs == 1 and saved.rejected == 1 and saved.measurements[0].image_id == "Image 002"
    )
    assert b"private details" not in (tmp_path / h.FILE).read_bytes()


def test_filters_pagination_weighted_mean_and_delete(tmp_path):
    batch = h.from_batch(snapshot("metalparts", "metalparts_autoencoder"))
    assert batch.measurements[0].flag is None and batch.measurements[0].threshold is None
    old = (datetime.now(UTC) - timedelta(days=33)).isoformat(timespec="microseconds")
    h.append(tmp_path, replace(batch, recorded=old))
    first = h.from_batch(snapshot())
    second = h.from_batch(snapshot("cashew", "spatial_mean"))
    pair = replace(
        first,
        workflow="Compare",
        measurements=(first.measurements[0], replace(second.measurements[0], inference_ms=8.0)),
    )
    h.append(tmp_path, pair)
    for _ in range(10):
        h.append(tmp_path, h.from_batch(snapshot()))
    page = h.browse(tmp_path)
    assert len(page.runs) == h.PAGE_SIZE and page.inputs == page.count == 12
    assert page.mean_ms == pytest.approx((2.125 * 12 + 8.0) / 13)
    assert h.browse(tmp_path, page=9).index == 1
    assert h.browse(tmp_path, days=30).count == 11
    assert h.browse(tmp_path, category="metalparts", days=7).count == 0
    assert h.browse(tmp_path, category="cashew", workflow="Compare").runs == (pair,)
    h.remove(tmp_path, snapshot=page.snapshot, run_id=pair.run_id)
    with pytest.raises(h.HistoryError, match="changed"):
        h.remove(tmp_path, snapshot=page.snapshot, run_id=None)
    assert h.browse(tmp_path).count == 11
    h.remove(tmp_path, snapshot=h.browse(tmp_path).snapshot, run_id=None)
    assert h.browse(tmp_path) == h.Page()


@pytest.mark.parametrize(
    "changes",
    [
        {"inference_ms": float("inf")},
        {"score": float("nan")},
        {"threshold": -1.0},
        {"flag": False},
        {"artifact": "private"},
        {"model_id": "unknown"},
        {"image_id": "private.png"},
    ],
)
def test_bad_result_never_opens_storage(tmp_path, changes):
    run = h.from_batch(snapshot())
    with pytest.raises(h.HistoryError):
        h.append(tmp_path, replace(run, measurements=(replace(run.measurements[0], **changes),)))
    assert not (tmp_path / h.FILE).exists()


def test_concurrent_replays_are_exactly_one_record(tmp_path):
    h.append(tmp_path, h.from_batch(snapshot()))
    run = h.from_batch(snapshot())
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: h.append(tmp_path, run), range(8)))
    assert h.browse(tmp_path).count == 2


def test_reject_foreign_schema_and_corruption_without_replacement(tmp_path):
    path = tmp_path / h.FILE
    path.parent.mkdir()
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE unrelated(note TEXT)")
    for payload in (path.read_bytes(), b"unreadable private input"):
        path.write_bytes(payload)
        for action in (
            lambda: h.browse(tmp_path),
            lambda: h.append(tmp_path, h.from_batch(snapshot())),
        ):
            with pytest.raises(h.HistoryError) as err:
                action()
            assert str(tmp_path) not in str(err.value)
            assert path.read_bytes() == payload


def test_malformed_record_is_not_displayed(tmp_path):
    h.append(tmp_path, h.from_batch(snapshot()))
    with closing(sqlite3.connect(tmp_path / h.FILE)) as db, db:
        db.execute("UPDATE fv_inspections SET details='malformed private path'")
    with pytest.raises(h.HistoryError) as err:
        h.browse(tmp_path)
    assert "private" not in str(err.value)


@pytest.mark.parametrize("suffix", ["", "-journal", "-wal", "-shm"])
def test_refuse_hardlinked_history_or_auxiliary_files(tmp_path, suffix):
    path = tmp_path / h.FILE
    path.parent.mkdir()
    other = tmp_path / "other"
    other.write_bytes(b"untouched")
    path.with_name(path.name + suffix).hardlink_to(other)
    with pytest.raises(h.HistoryError):
        h.append(tmp_path, h.from_batch(snapshot()))
    assert other.read_bytes() == b"untouched"


def test_missing_database_with_orphaned_sidecar_is_left_alone(tmp_path):
    path = tmp_path / h.FILE
    path.parent.mkdir()
    orphan = path.with_name(path.name + "-journal")
    orphan.write_bytes(b"untouched")
    with pytest.raises(h.HistoryError):
        h.append(tmp_path, h.from_batch(snapshot()))
    assert not path.exists() and orphan.read_bytes() == b"untouched"
