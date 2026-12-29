"""Bounded read-only follow-up on fabricated stored scalars, without model calls."""

from dataclasses import replace

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_history_export import seed, select
from test_launch_readiness import source_app as source_app
from test_reporting import snapshot
from test_review_app import button

from factoryvision.inference import history_summary as summary
from factoryvision.inference import inspection_history as h


def _toggle(at):
    return next(t for t in at.toggle if t.label == "Summarize all matching runs")


def test_same_model_set_required_and_order_does_not_change_results(tmp_path):
    a, b, c, d = seed(tmp_path)
    assert summary.workload([a, b, c, d]) == summary.Workload(4, 4, 5, 2, 1, 1, 1)
    reverse = replace(c, run_id="d" * 32, measurements=c.measurements[::-1])
    assert summary.compatible(c, reverse)
    assert len(summary.compare(c, reverse)) == 2
    for other in (a, b, c, d, replace(reverse, measurements=reverse.measurements[:1])):
        with pytest.raises(h.HistoryError):
            summary.compare(c, other)
    for change in (dict(artifact="f" * 64), dict(threshold=0.1)):
        altered = replace(a, run_id="f" * 32, measurements=(replace(a.measurements[0], **change),))
        assert not summary.compatible(a, altered)


def test_different_batch_sizes_and_absent_flags(tmp_path):
    _, b, _, _ = seed(tmp_path)
    second = replace(b.measurements[0], image_id="Image 002", inference_ms=8.125)
    other = replace(b, run_id="d" * 32, measurements=(*b.measurements, second))
    h.append(tmp_path, other)
    left, right = summary.compare(b, other)["metalparts_autoencoder"]
    assert left.count == 1 and right.count == 2
    assert left.above is right.above is None
    assert right.mean_ms == 5.125


def test_across_pages_collision_and_change_of_scope(source_app, tmp_path):
    base = h.from_batch(snapshot())
    for i in range(12):
        h.append(tmp_path, replace(base, run_id=f"{i:032x}", failed=int(i % 2 == 0)))
    at, _ = source_app
    at.run()
    button(at, "Inspection history").click().run()
    assert len(set(select(at, "Run details").options)) == 10
    assert not _toggle(at).value
    _toggle(at).set_value(True).run()
    assert not at.exception
    assert any("Incomplete batches · 6" in c.value for c in at.caption)
    assert len(set(select(at, "Compare against").options)) == 11
    select(at, "Compare against").set_value("0" * 32).run()
    assert not at.exception
    methods = next(t.value for t in at.table if "Above threshold" in t.value.columns)
    assert len(methods) == 2 and "Unavailable" not in list(methods["Above threshold"])
    counted = next(t.value for t in at.table if "Batch" in t.value.columns)
    assert list(counted["Failed"]) == [0, 1]
    assert not at.get("download_button")
    select(at, "Batch follow-up").set_value("failed").run()
    assert not _toggle(at).value
    _toggle(at).set_value(True).run()
    assert len(select(at, "Compare against").options) == 5
    h.append(tmp_path, replace(base, failed=1))
    button(at, "Refresh history").click().run()
    assert not at.exception and not _toggle(at).value
    button(at, "Close history").click().run()
    assert not any(t.label == "Summarize all matching runs" for t in at.toggle)
    assert h.browse(tmp_path).count == 13


def test_mixed_group_and_limit_do_not_offer_invalid_comparisons(source_app, tmp_path):
    a, _, _, _ = seed(tmp_path)
    at, _ = source_app
    at.run()
    button(at, "Inspection history").click().run()
    _toggle(at).set_value(True).run()
    assert any("No other compatible run" in i.value for i in at.info)
    for i in range(h.EXPORT_LIMIT - 3):
        h.append(tmp_path, replace(a, run_id=f"{i:032x}"))
    button(at, "Refresh history").click().run()
    assert not at.exception and not any(t.label == "Summarize all matching runs" for t in at.toggle)
    assert any("to compare all matches" in c.value for c in at.caption)


def test_unconfirmed_selection_fails_closed(source_app, tmp_path, monkeypatch):
    seed(tmp_path)
    at, _ = source_app
    at.run()
    button(at, "Inspection history").click().run()

    def stale(*_):
        raise h.HistoryError("private path")

    monkeypatch.setattr(h, "export_selection", stale)
    _toggle(at).set_value(True).run()
    assert not at.exception and any("History unavailable or changed" in e.value for e in at.error)
    assert all("private path" not in e.value for e in at.error)
    assert not any(s.label == "Compare against" for s in at.selectbox)
