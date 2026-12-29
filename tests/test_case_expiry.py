"""Retention reminders use the housekeeping instant and never load case pixels."""

from dataclasses import replace

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_case_library import FILTER, choose, selector
from test_follow_up import OPEN, RESOLVED, REVIEW, change
from test_launch_readiness import source_app as source_app
from test_memory_ui import toggle
from test_review_app import button
from test_visual_memory_ui import consent, control, reports
from test_visual_store import add
from test_visual_store import clock as clock

from factoryvision.app import case_library
from factoryvision.inference import visual_store as store


@pytest.mark.parametrize(("offset", "window"), [(14, None), (7, 14), (1, 7)])
@pytest.mark.parametrize(("kind", "end"), [("Crop", 30), ("Case", 90), ("Case", 180)])
def test_exact_window_edges_preserve_versions_and_deadlines(
    tmp_path, clock, kind, end, offset, window
):
    key = add(tmp_path)
    if end == 180:
        store.pin(tmp_path, store.inventory(tmp_path).token, key, confirmed=True)
    clock(end - offset, -1)
    before = store.inventory(tmp_path)
    entry = before.entries[0]
    prior = case_library.expiry(entry, before.as_of)
    assert (prior.window if prior else None) == window
    clock(end - offset)
    current = store.inventory(tmp_path)
    alert = case_library.expiry(current.entries[0], current.as_of)
    assert alert.kind == kind and alert.window == offset
    assert alert.deadline == (entry.photo_until if kind == "Crop" else entry.expires)
    assert current == before and current.token == before.token
    assert current.schema_version == 1


def test_window_follows_pin_and_renewal_but_never_restores_a_crop(tmp_path, clock):
    key = add(tmp_path)

    def state():
        inv = store.inventory(tmp_path)
        return inv, case_library.expiry(inv.entries[0], inv.as_of)

    clock(29)
    old, notice = state()
    store.pin(tmp_path, old.token, key, confirmed=True)
    assert notice == state()[1] and notice.label == "within 24 hours"
    clock(30)
    assert state()[1] is None
    clock(202)
    current, notice = state()
    assert notice.kind == "Case" and notice.window == 7
    store.pin(tmp_path, current.token, key, confirmed=True)
    assert not state()[0].entries[0].has_crop and state()[1] is None
    clock(382, -1)
    assert state()[1].window == 1
    clock(382)
    assert not store.inventory(tmp_path).entries


def warning(at):
    return [w.value for w in at.warning if w.value.startswith("Expiring soon")]


def test_alerts_scoped_before_queue_and_work_distinguished(source_app, clock, monkeypatch):
    at, engine = source_app
    root = engine.root
    assign, unassigned, closed = [add(root) for _ in range(3)]
    change(root, assign, replace(OPEN, team=2))
    for plan in [OPEN, REVIEW, RESOLVED]:
        change(root, closed, plan)
    clock(58)
    crop = add(root)
    clock(77)
    safe = add(root)

    def no_images(*args):
        pytest.fail("Warnings must use only inventory metadata")

    monkeypatch.setattr(store, "load", no_images)
    monkeypatch.setattr(store, "load_grids", no_images)
    inv = store.inventory(root)
    reports(at.run())
    assert "Crops 1 · Cases 3 · Cases with unfinished work 2" in warning(at)[0]
    choose(at, "Work queue", "Expiring soon")
    assert len(selector(at).options) == 4 and selector(at).value == crop
    assert not any(safe[:12] in label for label in selector(at).options)
    assert "Crop expires within 14 days" in selector(at).options[0]
    assert control(at, "radio", "Delete from visual memory").options == ["This case"]
    for key in (unassigned, assign, closed):
        selector(at).set_value(key).run()
        assert not at.exception and selector(at).value == key
        assert any("Unfinished work will be lost" in w.value for w in at.warning) == (key != closed)
    toggle(at, FILTER).set_value(True).run()
    control(at, "number_input", "Filter by team").set_value(2).run()
    assert selector(at).value == assign and len(selector(at).options) == 1
    assert "Crops 0 · Cases 1 · Cases with unfinished work 1" in warning(at)[0]
    choose(at, "Follow-up status", "Resolved")
    assert not warning(at) and not any(b.label == "Delete case" for b in at.button)
    assert store.inventory(root) == inv


def test_new_window_member_resets_confirmation_even_without_write(source_app, clock):
    at, engine = source_app
    one = add(engine.root)
    clock(0, 100)
    add(engine.root)
    clock(16)
    reports(at.run())
    choose(at, "Work queue", "Expiring soon")
    assert selector(at).value == one and len(selector(at).options) == 1
    consent(at, "I confirm permanent deletion of case").check().run()
    assert not button(at, "Delete case").disabled
    clock(16, 100)
    button(at, "Refresh visual memory").click().run()
    assert len(selector(at).options) == 2 and button(at, "Delete case").disabled
    clock(23, 100)
    button(at, "Refresh visual memory").click().run()
    assert "within 7 days" in warning(at)[0]
    clock(29, 100)
    button(at, "Refresh visual memory").click().run()
    assert "within 24 hours" in warning(at)[0]
    clock(30, 100)
    button(at, "Refresh visual memory").click().run()
    assert not warning(at) and not any(t.label == "Manage follow-up" for t in at.toggle)
    clock(89, 100)
    button(at, "Refresh visual memory").click().run()
    assert "Case expires within 24 hours" in selector(at).options[0]
    clock(90, 100)
    button(at, "Refresh visual memory").click().run()
    assert not at.exception and not warning(at) and not store.inventory(engine.root).entries
