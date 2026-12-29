"""Current-map comparison with generated frames and no real model access."""

from dataclasses import replace

import pytest
from test_app import app as app
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_app import run_button
from test_history_ui import upload
from test_memory_ui import toggle
from test_review_app import button
from test_visual_memory_ui import consent, control
from test_visual_retrieval import rectangle
from test_visual_retrieval_ui import choices, pick
from test_visual_store import clock as clock
from test_workbench_ui import fabricated_inspection_app as fabricated_inspection_app

from factoryvision.inference import inspection_history, review
from factoryvision.inference import visual_case as case
from factoryvision.inference import visual_store as store

OPEN = "Compare with visual memory"
PHOTOS = "Show both image regions"


def start(at, category="Cashew"):
    at.selectbox[0].set_value(category).run()
    upload(at, "Inspect")
    run_button(at).click().run()
    assert not at.exception and not toggle(at, OPEN).value
    bundle = at.session_state["fv_review_single_bundle"]
    result = bundle.source[0]
    result.spatial[72:92, 68:128] = 0.6
    return bundle


def earlier(root, bundle, *, part=7, source="Upload", same=False):
    e = bundle.records[0].evidence
    if not same:
        e = replace(e, inspection_id=review.run_id())
    record = review.revise(
        review.ReviewRecord(e), review.Decision.NEEDS_FURTHER_REVIEW, "", bundle.opened
    )
    visual = case.prepare(
        record,
        source,
        bundle.source[0],
        box=(25, 25, 75, 75),
        part=part,
        setup=42,
        tag=case.FOLLOW_UP,
    )
    return store.save(root, replace(visual, grid=rectangle(18)), permitted=True)


def groups(at, part=8):
    toggle(at, OPEN).set_value(True).run()
    control(at, "number_input", "Current part group").set_value(part)
    control(at, "number_input", "Current setup group").set_value(42).run()
    assert not at.exception


def verify(at, key):
    choices(at).set_value([key]).run()
    consent(at, "I verified").check().run()
    assert not at.exception and pick(at).value == key


@pytest.mark.parametrize("category", ["Cashew", "MetalParts (experimental)"])
def test_query_without_save_or_model_replay_and_clear(
    fabricated_inspection_app, tmp_path, clock, category, monkeypatch
):
    at, calls = fabricated_inspection_app
    bundle = start(at, category)
    assert len(calls) == 1 and not (tmp_path / store.FILE).exists()
    toggle(at, OPEN).set_value(True).run()
    assert any("No saved visual cases" in m.value for m in at.info)
    assert not (tmp_path / store.FILE).exists()
    key = earlier(tmp_path, bundle)
    earlier(tmp_path, bundle, part=8)
    earlier(tmp_path, bundle, source="Camera")
    earlier(tmp_path, bundle, same=True)
    before = store.inventory(tmp_path)
    seen = []
    load = store.load

    def track(*args):
        seen.append(args[-1])
        return load(*args)

    monkeypatch.setattr(store, "load", track)
    groups(at)
    assert len(choices(at).options) == 1 and not seen
    verify(at, key)
    assert not toggle(at, PHOTOS).value and not seen
    assert any("Same case" in c.value for c in at.caption)
    assert any("Same physical" in c.value for c in at.caption)
    assert any("Different source" in c.value for c in at.caption)
    count = len(at.image)
    toggle(at, PHOTOS).set_value(True).run()
    assert len(at.image) == count + 2 and seen == [key]
    assert at.session_state["fv_review_single_bundle"] is bundle
    assert bundle.records[0].decision == review.Decision.NOT_REVIEWED
    assert store.inventory(tmp_path) == before and not (tmp_path / inspection_history.FILE).exists()
    control(at, "slider", "Current horizontal region (%)").set_range(23, 75).run()
    assert not choices(at).value and not any(t.label == PHOTOS for t in at.toggle)
    verify(at, key)
    assert not toggle(at, PHOTOS).value
    control(at, "number_input", "Current part group").set_value(7).run()
    assert not any(c.label == "Compare earlier map" for c in at.selectbox)
    control(at, "slider", "Current vertical region (%)").set_range(0, 100).run()
    assert any("between 1%" in t.value for t in at.info)
    assert len(calls) == 1
    run_button(at).click().run()
    assert len(calls) == 2 and not toggle(at, OPEN).value
    button(
        at,
        "Clear image and results" if category == "Cashew" else "Clear MetalParts image and results",
    ).click().run()
    assert not at.exception and "fv_review_single_bundle" not in at.session_state
    assert not any(t.label == OPEN for t in at.toggle)


def test_crop_expiry_and_concurrent_delete(fabricated_inspection_app, tmp_path, clock):
    at, calls = fabricated_inspection_app
    bundle = start(at)
    key = earlier(tmp_path, bundle)
    groups(at)
    verify(at, key)
    toggle(at, PHOTOS).set_value(True).run()
    clock(30)
    at.run()
    assert not choices(at).value
    verify(at, key)
    assert any("Earlier crop expired" in i.value for i in at.info)
    assert not any(t.label == PHOTOS for t in at.toggle)
    store.remove(tmp_path, store.inventory(tmp_path).token, key, confirmed=True)
    at.run()
    assert not at.exception and not any(c.label == "Compare earlier map" for c in at.selectbox)
    assert len(calls) == 1


def test_newer_stale_weak_and_invalid_do_not_change_review(
    fabricated_inspection_app, tmp_path, clock, monkeypatch
):
    at, calls = fabricated_inspection_app
    bundle = replace(start(at), opened="2026-01-02T00:00:00.000000Z")
    at.session_state["fv_review_single_bundle"] = bundle
    clock(1)
    earlier(tmp_path, bundle)
    groups(at)
    assert any("Not saved earlier" in item.value for item in at.caption)
    assert any("No compatible earlier" in item.value for item in at.info)
    bundle.source[0].spatial[:] = 0
    at.run()
    assert any("insufficient map" in item.value for item in at.info)

    def invalid(*args):
        raise case.InvalidCase()

    monkeypatch.setattr(case, "project", invalid)
    at.run()
    assert not at.exception and any("Comparison unavailable" in item.value for item in at.warning)
    assert len(calls) == 1 and at.session_state["fv_review_single_bundle"] is bundle


@pytest.mark.parametrize("page", ["Compare", "Batch"])
def test_never_offer_on_other_workflows(fabricated_inspection_app, page):
    at, _ = fabricated_inspection_app
    upload(at, page)
    run_button(at).click().run()
    assert not at.exception and not any(t.label == OPEN for t in at.toggle)
