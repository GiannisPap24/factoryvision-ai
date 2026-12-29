"""A filtered library cannot silently search or remove hidden cases."""

from dataclasses import replace
from datetime import date

from streamlit.testing.v1 import AppTest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import entry
from test_launch_readiness import source_app as source_app
from test_memory_ui import toggle
from test_review_app import button
from test_visual_memory_ui import consent, control, reports
from test_visual_retrieval import rectangle, seed
from test_visual_retrieval_ui import choices, search
from test_visual_store import clock as clock
from test_visual_store import visual

from factoryvision.app.case_library import Filters
from factoryvision.inference import visual_store as store

FILTER = "Filter case library"


def choose(at, label, value):
    control(at, "selectbox", label).set_value(value).run()
    assert not at.exception


def selector(at):
    return control(at, "selectbox", "Visual case")


def test_combined_filters_and_scoped_search(source_app, clock):
    at, engine = source_app
    a = seed(engine.root, 2, rectangle(18))
    store.pin(engine.root, store.inventory(engine.root).token, a, confirmed=True)
    clock(1)
    b = seed(engine.root, 3, rectangle(19))
    clock(2)
    q = seed(engine.root, 1, rectangle())
    reports(at.run())
    toggle(at, FILTER).set_value(True).run()
    choose(at, "Product", "Cashew")
    choose(at, "Case source", "Upload")
    choose(at, "Observation", "Needs further review")
    choose(at, "Review state", "Needs further review")
    control(at, "number_input", "Filter by setup group").set_value(7).run()
    assert len(selector(at).options) == 3 and selector(at).value == q
    assert control(at, "radio", "Delete from visual memory").options == ["This case"]
    choose(at, "Reference status", "Standard case")
    assert len(selector(at).options) == 2
    search(at)
    assert len(choices(at).options) == 1 and b[:12] in choices(at).options[0]
    assert not any(a[:12] in row for row in choices(at).options)
    consent(at, "I confirm permanent deletion of case").check().run()
    assert not button(at, "Delete case").disabled
    control(at, "number_input", "Filter by part group").set_value(1).run()
    assert selector(at).value == q and button(at, "Delete case").disabled
    assert not toggle(at, "Find earlier maps").value
    choose(at, "Product", "MetalParts")
    assert any("No visual cases match" in item.value for item in at.info)
    assert not any(b.label == "Delete case" for b in at.button)
    toggle(at, FILTER).set_value(False).run()
    assert len(selector(at).options) == 3
    toggle(at, FILTER).set_value(True).run()
    assert len(selector(at).options) == 3
    choose(at, "Reference status", "Reference")
    assert selector(at).value == a and len(selector(at).options) == 1
    consent(at, "I confirm permanent deletion of case").check().run()
    button(at, "Delete case").click().run()
    assert not at.exception and any("No visual cases match" in i.value for i in at.info)
    assert {e.key for e in store.inventory(engine.root).entries} == {q, b}


def test_dates_batch_scope_and_follow_up(source_app, clock):
    at, engine = source_app
    a = seed(engine.root, 2, rectangle(18))
    clock(1)
    v = visual()
    b = store.save(engine.root, replace(v, info=replace(v.info, source="Batch")), permitted=True)
    clock(2)
    v2 = visual()
    store.save(engine.root, replace(v2, info=replace(v2.info, source="Batch")), permitted=True)
    rows = store.inventory(engine.root).entries
    assert [r.key for r in Filters(start=date(2026, 1, 2), end=date(2026, 1, 2)).apply(rows)] == [b]
    reports(at.run())
    toggle(at, FILTER).set_value(True).run()
    toggle(at, "Follow-up first, oldest saved first").set_value(True).run()
    assert selector(at).value == a
    choose(at, "Case source", "Batch")
    choose(at, "Batch review ID", v.info.evidence.inspection_id)
    assert selector(at).value == b and len(selector(at).options) == 1
    control(at, "date_input", "Saved from (UTC)").set_value(date(2026, 1, 3))
    control(at, "date_input", "Saved through (UTC)").set_value(date(2026, 1, 2)).run()
    assert not at.exception and any("end date" in item.value for item in at.warning)
    assert not any(t.label == "Show saved visuals" for t in at.toggle)


def test_second_session_cannot_reuse_confirmation_after_inventory_change(source_app, clock):
    first, engine = source_app
    key = seed(engine.root, 1, rectangle())
    second = AppTest.from_function(entry, args=(engine,), default_timeout=10)
    reports(first.run())
    reports(second.run())
    toggle(first, FILTER).set_value(True).run()
    choose(first, "Reference status", "Standard case")
    consent(first, "I confirm permanent deletion of case").check().run()
    assert not toggle(second, FILTER).value and button(second, "Delete case").disabled
    consent(second, "I may keep this map").check().run()
    button(second, "Pin as reference").click().run()
    button(first, "Delete case").click().run()
    assert not first.exception and any("No visual cases match" in item.value for item in first.info)
    assert store.inventory(engine.root).entries[0].key == key
    toggle(first, FILTER).set_value(False).run()
    assert button(first, "Delete case").disabled
