"""Both Batch tabs point at one successful input, including sparse and filtered batches."""

import pytest
from test_app import app as app
from test_app import batch_open, run_button
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inference import encoded
from test_region_evidence import frames, image_selector
from test_review_app import button, review_widget

from factoryvision.inference import batch
from factoryvision.inference import review as rv


def setup(app, monkeypatch):
    at, engine = batch_open(
        app, monkeypatch, [encoded(color=21), b"bad", encoded(color=23), encoded(color=24)]
    )
    peaks = iter(frames(0, 0, 8))
    monkeypatch.setattr(batch, "summarize_frame", lambda *_: next(peaks))
    at.checkbox(key="batch_ack").check().run()
    run_button(at).click().run()
    monkeypatch.setattr(
        engine, "inspect", lambda *_: pytest.fail("No rerun for selection or review")
    )
    assert not at.exception and not at.error
    return at


def selected(at):
    return review_widget(at, "selectbox", "Result to review")


def decision(at):
    return review_widget(at, "selectbox", "Human decision")


def same(at, i):
    image = ("Image 001", "Image 003", "Image 004")[i]
    assert not at.exception and not at.error
    assert selected(at).value == i and image_selector(at).value == image
    assert any(h.value.startswith(image + " ·") for h in at.subheader)
    assert any("Reviewing " + image in m.value for m in at.markdown)
    assert at.session_state["fv_review_batch_bundle"].records[i].evidence.image_id == image


def test_sparse_batch_bidirectional_selection_and_queue_across_reports(app, monkeypatch):
    at = setup(app, monkeypatch)
    same(at, 0)
    files = at.session_state["batch_exports"]
    image_selector(at).set_value("Image 003").run()
    same(at, 1)
    decision(at).set_value(rv.Decision.NEEDS_FURTHER_REVIEW)
    at.text_area[0].set_value("Verify edge")
    button(at, "Save human review").click().run()
    same(at, 1)
    bundle = at.session_state["fv_review_batch_bundle"]
    assert [r.comment for r in bundle.records] == ["", "Verify edge", ""]
    selected(at).set_value(0).run()
    same(at, 0)
    button(at, "Next follow-up · 1").click().run()
    same(at, 1)
    button(at, "Next pending · 2").click().run()
    same(at, 2)
    at.selectbox("workspace_page").set_value("Reports").run()
    same(at, 2)
    selected(at).set_value(1).run()
    same(at, 1)
    at.selectbox("workspace_page").set_value("Batch inspection").run()
    same(at, 1)
    assert at.text_area[0].value == "Verify edge"
    assert at.session_state["batch_exports"] is files
    assert at.session_state["fv_review_batch_bundle"] is bundle


def test_region_filter_can_narrow_and_queue_can_leave_it(app, monkeypatch):
    at = setup(app, monkeypatch)
    region = at.selectbox("batch_region_filter")
    left = next(v for v in region.options if v.startswith("Top left"))
    right = next(v for v in region.options if v.startswith("Bottom right"))
    region.set_value(left).run()
    same(at, 0)
    image_selector(at).set_value("Image 003").run()
    same(at, 1)
    selected(at).set_value(0).run()
    same(at, 0)
    assert at.selectbox("batch_region_filter").value == left
    selected(at).set_value(2).run()
    same(at, 2)
    assert at.selectbox("batch_region_filter").value == "All scored inputs"
    assert any("Region filter cleared" in m.value for m in at.info)
    at.selectbox("batch_region_filter").set_value(left).run()
    same(at, 0)
    at.selectbox("batch_region_filter").set_value(right).run()
    same(at, 2)
    button(at, "Next pending · 3").click().run()
    same(at, 0)
    assert at.selectbox("batch_region_filter").value == "All scored inputs"
    image_selector(at).set_value("Image 003").run()
    at.selectbox("batch_region_filter").set_value(left).run()
    same(at, 1)
    at.selectbox("batch_region_filter").set_value("All scored inputs").run()
    same(at, 1)


def test_drafts_stay_per_image_until_explicit_save_or_discard(app, monkeypatch):
    at = setup(app, monkeypatch)
    original = at.session_state["fv_review_batch_bundle"]
    before = rv.json_bytes(original.records)
    decision(at).set_value(rv.Decision.AGREES_WITH_RESULT).run()
    at.text_area[0].set_value("Edge one").run()
    assert any("Unsaved drafts · Image 001" in m.value for m in at.info)
    image_selector(at).set_value("Image 003").run()
    same(at, 1)
    assert at.text_area[0].value == "" and decision(at).value == rv.Decision.NOT_REVIEWED
    decision(at).set_value(rv.Decision.NEEDS_FURTHER_REVIEW).run()
    at.text_area[0].set_value("Edge three").run()
    selected(at).set_value(0).run()
    same(at, 0)
    assert at.text_area[0].value == "Edge one"
    assert decision(at).value == rv.Decision.AGREES_WITH_RESULT
    assert rv.json_bytes(at.session_state["fv_review_batch_bundle"].records) == before
    button(at, "Discard draft").click().run()
    same(at, 0)
    assert at.text_area[0].value == "" and decision(at).value == rv.Decision.NOT_REVIEWED
    at.selectbox("workspace_page").set_value("Reports").run()
    selected(at).set_value(1).run()
    same(at, 1)
    assert at.text_area[0].value == "Edge three"
    button(at, "Save human review").click().run()
    assert not any("Unsaved drafts" in m.value for m in at.info)
    updated = at.session_state["fv_review_batch_bundle"]
    assert [len(r.history) for r in updated.records] == [0, 1, 0]
    assert b"Edge three" in rv.csv_bytes(updated.records) and b"Edge one" not in rv.csv_bytes(
        updated.records
    )
    at.text_area[0].set_value("Do not retain").run()
    assert not any(t.label == "Prepare a visual case" for t in at.toggle)
    button(at, "Discard draft").click().run()
    assert at.text_area[0].value == "Edge three"
    at.text_area[0].set_value("Do not retain").run()
    button(at, "Clear report and batch").click().run()
    assert not any(k.startswith("fv_review_batch_") for k in at.session_state)
    assert not at.exception


def test_invalid_note_not_restored_or_exported(app, monkeypatch):
    at = setup(app, monkeypatch)
    at.text_area[0].set_value("invalid/observation").run()
    assert any("Invalid text" in item.value for item in at.warning)
    selected(at).set_value(1).run()
    selected(at).set_value(0).run()
    same(at, 0)
    assert at.text_area[0].value == ""
    assert b"invalid" not in rv.json_bytes(at.session_state["fv_review_batch_bundle"].records)
