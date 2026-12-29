"""Batch intensity uses raw maps, identical geometry and equal frame weights."""

from dataclasses import replace

import numpy as np
import pytest
from test_app import app as app
from test_app import batch_open, run_button
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inference import encoded
from test_launch_readiness import source_app as source_app
from test_review_app import button

from factoryvision.inference.recurrence import regional_intensity, summarize_frame


def frame(number, raw):
    return summarize_frame(np.full((20, 30, 3), number, dtype=np.uint8), raw)


def test_pixel_centre_partitions_and_mean_of_raw_frames():
    raw = np.arange(77, dtype=np.float32).reshape(7, 11)
    first = frame(1, raw)
    # Row counts 2,3,2 and column counts 4,3,4.
    assert first.means == (7, 10.5, 14, 34.5, 38, 41.5, 62, 65.5, 69)
    raw[:] = 0
    assert first.means[0] == 7
    second = frame(2, raw)
    third = frame(3, np.full_like(raw, 6))
    summary = regional_intensity([first, second, third, frame(1, raw)])
    assert summary.indices == (0, 1, 2) and summary.duplicates == 1 and not summary.missing
    assert summary.means == pytest.approx([(n + 6) / 3 for n in first.means])
    assert regional_intensity([third, first, second]).means == summary.means
    assert first.cell == 8 and second.cell is None and third.cell is None


def test_incompatible_and_missing_never_silently_change_the_denominator():
    a = frame(1, np.eye(4))
    with pytest.raises(ValueError):
        regional_intensity([a, frame(2, np.eye(5))])
    with pytest.raises(ValueError):
        regional_intensity([a, replace(a, image_size=(20, 30))])
    assert not regional_intensity([]).means
    assert frame(9, np.ones((4, 2))).means is None
    invalid = frame(2, np.full((4, 4), np.nan))
    negative = frame(3, -np.eye(4))
    broken = replace(frame(4, np.eye(4)), means=(float("inf"),) * 9)
    result = regional_intensity([invalid, frame(2, np.eye(4)), negative, broken, a])
    assert result.indices == (4,) and not result.means
    assert result.missing == 3 and result.duplicates == 1


def test_demo_explains_why_flat_example_contributes(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    assert not at.toggle("demo_region_intensity").value
    at.toggle("demo_region_intensity").set_value(True).run()
    assert any("5 of 6 frames included" in c.value for c in at.caption)
    assert any("4 of 6 frames counted" in c.value for c in at.caption)
    at.selectbox("demo_region_trace").set_value(0).run()
    (table,) = [t.value for t in at.table if "Raw mean" in t.value.columns]
    assert list(table["Input"]) == [f"Pattern {i}" for i in range(1, 6)]
    assert list(table["Raw mean"]) == ["15.9375"] * 3 + ["0", "0"]
    (grid,) = [
        t.value for t in at.table if "Frame" in t.value.columns and "Left" in t.value.columns
    ]
    assert grid["Left"][0] == "9.5625"
    button(at, "Generate synthetic demo").click().run()
    assert not at.exception and not at.toggle("demo_region_intensity").value


def test_batch_preserves_exports_and_original_input_ordinals(app, monkeypatch):
    photo = encoded(color=122)
    at, engine = batch_open(app, monkeypatch, [photo, b"invalid", photo, encoded(color=120)])
    calls = []
    real = engine.inspect

    def inspect(*args):
        calls.append(1)
        return replace(real(*args), spatial=np.full((7, 11), len(calls), dtype=np.float32))

    monkeypatch.setattr(engine, "inspect", inspect)
    at.checkbox[0].check().run()
    run_button(at).click().run()
    exports = at.session_state["batch_exports"]
    at.toggle("batch_region_0_intensity").set_value(True).run()
    at.selectbox("batch_region_0_trace").set_value(8).run()
    assert not at.exception
    (values,) = [t.value for t in at.table if "Raw mean" in t.value.columns]
    assert list(values["Input"]) == ["Image 001", "Image 004"] and list(values["Raw mean"]) == [
        "1",
        "3",
    ]
    assert at.session_state["batch_exports"] is exports and len(calls) == 3
    assert all(
        b"means" not in payload and b"pixel_digest" not in payload
        for payload in (exports.json, exports.csv)
    )
