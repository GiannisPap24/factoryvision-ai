"""Exercise the actual Reports controls with fabricated cases and no model access."""

from dataclasses import replace
from datetime import date

from streamlit.testing.v1 import AppTest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_case_library import FILTER, choose, selector
from test_follow_up import OPEN, RESOLVED, REVIEW, change
from test_launch_readiness import entry
from test_launch_readiness import source_app as source_app
from test_memory_ui import toggle
from test_review_app import button
from test_visual_memory_ui import consent, control, reports
from test_visual_store import add
from test_visual_store import clock as clock

from factoryvision.inference import follow_up as flow
from factoryvision.inference import visual_store as store

MANAGE = "Manage follow-up"
QUEUE = "Work queue"
CONFIRM = "I confirm local follow-up"


def edit(at):
    toggle(at, MANAGE).set_value(True).run()
    assert not at.exception


def save(at, label):
    assert button(at, label).disabled
    consent(at, CONFIRM).check().run()
    button(at, label).click().run()
    assert not at.exception and any("saved" in msg.value for msg in at.success)
    assert not any("not saved" in msg.value for msg in at.warning)


def test_open_handoff_review_resolve_reopen_across_sessions(source_app, clock):
    at, engine = source_app
    key = add(engine.root)
    clock(1)
    other = add(engine.root)
    reports(at.run())
    selector(at).set_value(key).run()
    edit(at)
    assert not any(b.label == "Open case" for b in at.button)
    control(at, "number_input", "Assigned team").set_value(7).run()
    consent(at, CONFIRM).check().run()
    choose(at, "Priority", "High")
    save(at, "Open case")
    assert selector(at).value == key
    edit(at)
    control(at, "number_input", "Assigned team").set_value(8).run()
    save(at, "Update assignment")
    edit(at)
    choose(at, "Next status", "Under review")
    save(at, "Start review")
    assert selector(at).value == key
    second = AppTest.from_function(entry, args=(engine,), default_timeout=10)
    reports(second.run())
    choose(second, QUEUE, "Shift handover")
    assert selector(second).value == key and "Team 8" in selector(second).options[0]
    edit(second)
    choose(second, "Next status", "Resolved")
    assert not any(b.label == "Resolve case" for b in second.button)
    choose(second, "Review outcome", "Disagrees with result")
    save(second, "Resolve case")
    assert any("No visual cases" in m.value for m in second.info)
    choose(second, QUEUE, "Awaiting triage")
    assert selector(second).value == other
    choose(second, QUEUE, "Resolved")
    assert selector(second).value == key
    assert any("Original review · Needs further review" in x.value for x in second.caption)
    edit(second)
    save(second, "Reopen case")
    choose(second, QUEUE, "Shift handover")
    assert "Reopened" in selector(second).options[0]
    edit(second)
    choose(second, "Next status", "Under review")
    save(second, "Start review")
    control(second, "number_input", "History page").set_value(2).run()
    assert any("1 · Open" in m.value for m in second.markdown)
    result = next(e for e in store.inventory(engine.root).entries if e.key == key)
    assert [c.plan.team for c in result.history] == [7, 8, 8, 8, 8, 8]
    assert result.history[3].plan.outcome == "Disagrees with result"
    assert result.info.decision == "NEEDS_FURTHER_REVIEW"


def test_deadlines_order_filters_and_limited_actions(source_app, clock):
    at, engine = source_app
    keys = [add(engine.root) for _ in range(5)]
    a, b, c, d, other = keys
    for key, plan in zip(
        keys,
        [
            OPEN,
            replace(OPEN, priority="Low"),
            replace(OPEN, team=2, due=date(2026, 1, 3)),
            replace(OPEN, team=8),
            replace(OPEN, due=date(2026, 1, 4)),
        ],
        strict=True,
    ):
        change(engine.root, key, plan)
    change(engine.root, d, REVIEW)
    change(engine.root, d, RESOLVED)
    clock(2)
    reports(at.run())
    choose(at, QUEUE, "Shift handover")
    assert selector(at).value == a and len(selector(at).options) == 4
    assert all(k[:12] in opt for k, opt in zip((a, b, c, other), selector(at).options, strict=True))
    assert selector(at).options[0].startswith(a[:12]) and "Overdue" in selector(at).options[0]
    assert control(at, "radio", "Delete from visual memory").options == ["This case"]
    choose(at, QUEUE, "Due today")
    assert selector(at).value == c
    choose(at, QUEUE, "Overdue")
    toggle(at, FILTER).set_value(True).run()
    control(at, "number_input", "Filter by team").set_value(7).run()
    choose(at, "Follow-up status", "Open")
    choose(at, "Filter by priority", "Low")
    assert selector(at).value == b and len(selector(at).options) == 1
    edit(at)
    choose(at, "Next status", "Under review")
    consent(at, CONFIRM).check().run()
    choose(at, "Filter by priority", "High")
    assert selector(at).value == a and not toggle(at, MANAGE).value
    choose(at, "Follow-up status", "Resolved")
    assert not any(t.label == MANAGE for t in at.toggle)


def test_other_writer_invalidates_form_and_expiry_blocks_opening(source_app, clock):
    at, engine = source_app
    clock(0, 1000)
    key = add(engine.root)
    reports(at.run())
    edit(at)
    control(at, "number_input", "Assigned team").set_value(42).run()
    consent(at, CONFIRM).check().run()
    change(engine.root, key, OPEN)
    button(at, "Open case").click().run()
    assert not at.exception and not toggle(at, MANAGE).value
    assert any("Follow-up was not saved" in msg.value for msg in at.warning)
    assert store.inventory(engine.root).entries[0].current == OPEN
    button(at, "Refresh visual memory").click().run()
    assert not any("not saved" in msg.value for msg in at.warning)
    change(engine.root, key, REVIEW)
    change(engine.root, key, RESOLVED)
    # The expiry day has begun, but the original case still has 1 ms left.
    clock(90)
    button(at, "Refresh visual memory").click().run()
    edit(at)
    assert not any(b.label == "Reopen case" for b in at.button)
    assert not at.exception and any("deadline" in x.value for x in at.warning)
    clock(90, 1000)
    button(at, "Refresh visual memory").click().run()
    assert not any(t.label == MANAGE for t in at.toggle)


def test_follow_up_limit_shown_without_resurrecting_a_case(source_app, clock, monkeypatch):
    at, engine = source_app
    monkeypatch.setattr(flow, "MAX_CHANGES", 3)
    key = add(engine.root)
    for plan in [OPEN, REVIEW, RESOLVED]:
        change(engine.root, key, plan)
    reports(at.run())
    edit(at)
    assert any("read-only" in m.value for m in at.warning)
