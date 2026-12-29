"""Lot registration, identity and session lifecycle without models."""

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_launch_readiness import source_app as source_app
from test_lot_recurrence import record, series
from test_reinspection_ui import find
from test_review_app import button

from factoryvision.inference import inspection_access as access
from factoryvision.inference import visual_store


def start(at):
    at.run().selectbox("workspace_page").set_value("Reports").run()
    at.toggle("fv_lot_open").set_value(True).run()
    assert not at.exception


def register(at, key):
    find(at.selectbox, "View to register").set_value(key).run()
    assert button(at, "Register view").disabled
    find(at.checkbox, "I verified these landmarks").check().run()
    button(at, "Register view").click().run()
    assert not at.exception


def grids(at):
    return [e.proto.body for e in at.get("html") if "Registered peaks for" in e.proto.body]


def test_two_lots_must_be_registered_before_recurrence(source_app):
    at, engine = source_app
    keys = series(engine.root)
    start(at)
    for key in keys:
        assert find(at.checkbox, "I verified independent").disabled
        register(at, key)
    assert not grids(at)
    find(at.checkbox, "I verified independent").check().run()
    assert len(grids(at)) == 2 and all("2 / 2" in table for table in grids(at))
    assert any("Top left" in m.value for m in at.markdown)
    assert find(at.selectbox, "Counted view").value in keys
    button(at, "Remove registration").click().run()
    assert not grids(at)
    register(at, keys[-1])
    assert not find(at.checkbox, "I verified independent").value
    button(at, "Clear registrations").click().run()
    assert not at.exception and find(at.checkbox, "I verified independent").disabled
    at.selectbox("workspace_page").set_value("Overview").run()
    assert "fv_lot_marks" not in at.session_state


def test_ambiguous_peak_and_inventory_changes(source_app):
    at, engine = source_app
    start(at)
    assert any("Two production lots" in m.value for m in at.info)
    keys = series(engine.root)
    record(engine.root, "B", 5, ())
    record(engine.root, None, 10)
    at.run()
    find(at.slider, "Part left").set_value((1, 10)).run()
    assert any("landmarks" in m.value for m in at.warning)
    find(at.slider, "Part left").set_value((0, 100)).run()
    for key in keys:
        register(at, key)
    token = visual_store.inventory(engine.root).token
    visual_store.pin(engine.root, token, keys[0], confirmed=True)
    at.run()
    assert find(at.checkbox, "I verified independent").disabled
    assert not at.exception and not grids(at)
    at.toggle("fv_lot_open").set_value(False).run()
    assert "fv_lot_marks" not in at.session_state


def test_operator_has_no_group_action(source_app, station):
    at, engine = source_app
    users, pw = station
    with access.bind(engine.root, users["operator"]):
        series(engine.root)
    sign_in(at.run(), "operator", pw)
    at.selectbox("workspace_page").set_value("Reports").run()
    assert not at.exception and not any(w.key == "fv_lot_open" for w in at.toggle)
