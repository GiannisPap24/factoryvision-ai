"""Trace counted peaks back to batch ordinals without exposing RGB digests."""

from dataclasses import replace

import numpy as np
import pytest
from test_app import app as app
from test_app import batch_open, run_button
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inference import encoded
from test_launch_readiness import source_app as source_app
from test_review_app import button

from factoryvision.inference.recurrence import FramePeak, count_regions


def frames(*cells):
    return [FramePeak((60, 90), (3, 3), bytes([i]) * 32, cell) for i, cell in enumerate(cells)]


def test_ties_and_singletons_do_not_promote_a_winner():
    for cells in ((), (3,), (2, 3), (0, 1, None, 2)):
        assert count_regions(frames(*cells)).repeated_leaders == ()
    assert count_regions(frames(1, 4, 4, 1, None, 2)).repeated_leaders == (1, 4)
    assert count_regions(frames(4, 4, 0, 1, 1, 4)).repeated_leaders == (4,)


def test_duplicate_of_ambiguous_stays_excluded_even_with_different_peak():
    a, b, c = frames(None, 0, 3)
    result = count_regions([a, b, replace(a, cell=7), c, replace(c, cell=4)])
    assert [v.cell for v in result.votes] == [None, 0, None, 3, None]
    assert [v.duplicate_of for v in result.votes] == [None, None, 0, None, 3]
    assert sum(result.counts) + result.duplicates + result.ambiguous == len(result.votes)
    assert result.ambiguous == 1 and result.duplicates == 2


@pytest.mark.parametrize("bad", [True, -1, 9, 0.1])
def test_bad_internal_cell_cannot_be_counted_as_another_region(bad):
    with pytest.raises(ValueError):
        count_regions(frames(bad))


def evidence(at):
    assert not at.exception
    return [t.value for t in at.table if "Reason or region" in t.value.columns]


def image_selector(at):
    return next(s for s in at.selectbox if s.label == "Inspect individual result")


def test_demo_contributions(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    (table,) = evidence(at)
    assert list(table["Counted"]) == ["Yes"] * 4 + ["No", "No"]
    assert list(table["Reason or region"]) == ["Top left"] * 3 + [
        "Bottom right",
        "No unique peak region",
        "Duplicate of Pattern 1",
    ]
    assert any("3 of 4 counted frames" in m.value for m in at.markdown)
    assert not any("digest" in col.lower() for col in table.columns)


def test_separate_groups_keep_original_batch_ordinals_and_no_extra_exports(app, monkeypatch):
    first = encoded(color=125)
    second = encoded(color=126)
    at, engine = batch_open(app, monkeypatch, [first, b"bad", second, first, encoded(color=127)])
    original = engine.inspect
    calls = []

    def localized(*args):
        calls.append(True)
        n = 64 if len(calls) == 2 else 128
        spatial = np.zeros((n, n), dtype=np.float32)
        spatial[0, 0 if len(calls) < 4 else n - 1] = 1
        return replace(original(*args), spatial=spatial)

    monkeypatch.setattr(engine, "inspect", localized)
    at.checkbox[0].check().run()
    run_button(at).click().run()
    tables = evidence(at)
    assert len(tables) == 2
    assert list(tables[0]["Input"]) == ["Image 003"]
    assert list(tables[1]["Input"]) == ["Image 001", "Image 004", "Image 005"]
    assert list(tables[1]["Reason or region"]) == [
        "Top left",
        "Duplicate of Image 001",
        "Top right",
    ]
    assert any("No region received" in c.value for c in at.caption)
    assert any("At least two distinct" in c.value for c in at.caption)
    files = at.session_state["batch_exports"]
    for document in (files.csv, files.json):
        assert b"Duplicate of" not in document and b"Top left" not in document
    at.selectbox("batch_detail").set_value("Image 005").run()
    options = at.selectbox("batch_region_filter").options
    assert len(options) == 5 and options[0] == "All scored inputs"
    widgets = {image_selector(at).id}
    for location, size, number in [
        ("Top left", 64, 3),
        ("Duplicate", 128, 4),
        ("Top left", 128, 1),
        ("Top right", 128, 5),
    ]:
        selected = next(
            v for v in options if v.startswith(location) and v.endswith(f"{size} × {size} map")
        )
        assert "80 × 40 px" in selected
        at.selectbox("batch_region_filter").set_value(selected).run()
        identifier = f"Image {number:03}"
        selector = image_selector(at)
        assert selector.id not in widgets
        widgets.add(selector.id)
        assert selector.options == [identifier]
        assert selector.value == identifier and not at.exception
        assert any(item.value.startswith(identifier) for item in at.subheader)
    at.selectbox("batch_region_filter").set_value(options[0]).run()
    assert at.selectbox("batch_detail").options == [
        "Image 001",
        "Image 003",
        "Image 004",
        "Image 005",
    ]
    assert len(calls) == 4 and not at.exception
    assert at.session_state["batch_exports"] is files
    button(at, "Clear batch").click().run()
    assert "batch_region_filter" not in at.session_state and "batch_detail" not in at.session_state


def test_missing_peak_is_separate_from_a_tie_and_does_not_hide_unscored_rows(app, monkeypatch):
    from factoryvision.inference import batch

    at, _ = batch_open(app, monkeypatch, [encoded(color=i) for i in range(4)] + [b"bad"])
    peaks = iter([*frames(None, 0, 0), None])
    monkeypatch.setattr(batch, "summarize_frame", lambda *_: next(peaks))
    at.checkbox[0].check().run()
    run_button(at).click().run()
    initial = at.session_state["batch_report"]
    options = at.selectbox("batch_region_filter").options
    for name, ids in (
        ("Top left", ["Image 002", "Image 003"]),
        ("No unique peak", ["Image 001"]),
        ("No spatial", ["Image 004"]),
    ):
        at.selectbox("batch_region_filter").set_value(
            next(v for v in options if v.startswith(name))
        ).run()
        assert not at.exception and image_selector(at).options == ids
        if len(ids) > 1:
            image_selector(at).set_value(ids[-1]).run()
            assert image_selector(at).value == ids[-1]
        assert at.session_state["batch_report"] is initial
        assert initial.count("rejected") == 1
