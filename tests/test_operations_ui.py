"""Role-specific dashboards. Only synthetic station accounts and generated images."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inference import encoded
from test_inspection_access import station as station
from test_inspection_access_ui import labels, sign_in
from test_launch_readiness import source_app as source_app
from test_manual_inspection import add as manual_case
from test_operations import cold_pair
from test_reporting import snapshot
from test_review_app import button
from test_visual_store import add
from test_visual_store import clock as clock

from factoryvision.app import dashboard_ui
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference import manual_store as manual
from factoryvision.inference import operations as ops
from factoryvision.inference import visual_store as store


def html(at):
    return "".join(x.proto.body for x in at.get("html"))


def test_researcher_sees_only_packaged_pair_no_workspaces(source_app, station, monkeypatch):
    at, engine = source_app
    users, password = station

    def forbidden(*args, **kwargs):
        pytest.fail("No access to inspection inputs or local artifacts")

    for obj, name in [
        (manual, "expire"),
        (store, "expire"),
        (engine, "statuses"),
        (history, "browse"),
    ]:
        monkeypatch.setattr(obj, name, forbidden)
    sign_in(at.run(), "researcher", password)
    assert at.title[0].value == "Research evidence"
    assert labels(at) == {"Sign out of station"}
    assert not at.file_uploader and not at.get("download_button")
    assert not any(s.key == "workspace_page" for s in at.selectbox)
    assert any("0.9376" in s.value for s in at.markdown)
    assert at.code and "Station storage" not in html(at)
    at.selectbox[1].set_value("feature_memory").run()
    assert at.info and not at.exception
    at.selectbox[0].set_value("MetalParts").run()
    assert at.selectbox[1].value != at.selectbox[2].value and not at.exception
    access.disable(engine.root, users["administrator"], "shift-researcher")
    at.run()
    assert labels(at) == {"Sign in"} and not at.code


def test_owner_can_choose_views_without_opening_history(source_app, monkeypatch):
    at, engine = source_app
    at.run()
    assert "Station storage" in html(at) and "Unverified" in html(at)
    assert "Manual without AI" in labels(at)
    at.radio("fv_owner_dashboard").set_value("Supervision").run()
    assert "Team assignments" in [s.value for s in at.subheader]
    assert not at.exception and "fv_history_mode" not in at.session_state
    at.toggle("fv_operations_trends").set_value(True).run()
    assert any("No saved runs" in s.value for s in at.info)
    assert "fv_history_mode" not in at.session_state
    at.radio("fv_owner_dashboard").set_value("Research evidence").run()
    assert at.code and not at.exception and not at.file_uploader
    at.radio("fv_owner_dashboard").set_value("Inspection").run()
    monkeypatch.setattr(
        dashboard_ui, "disk_usage", lambda root: (_ for _ in ()).throw(OSError("secret"))
    )
    button(at, "Refresh status").click().run()
    assert "Unavailable" in html(at) and "secret" not in html(at)
    assert not list(engine.root.iterdir())


def test_operator_direct_manual_session_camera_and_search(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "operator", password)
    assert at.title[0].value == "Operator dashboard" and not at.radio
    assert "No reading" in html(at) and not at.camera_input
    button(at, "Manual without AI").click().run()
    assert at.toggle("manual_mode").value and at.file_uploader
    assert "Use reading on dashboard" not in labels(at)
    at.radio("inspect_source").set_value("Camera").run()
    at.camera_input[0].set_value(
        ("still.jpg", encoded(size=(640, 480), fmt="JPEG"), "image/jpeg")
    ).run()
    assert "fv_camera_check" not in at.session_state
    button(at, "Use reading on dashboard").click().run()
    stamp = at.session_state["fv_camera_check"]
    assert stamp[1:3] == (640, 480) and len(stamp) == 5
    button(at, "Overview").click().run()
    assert "640 × 480" in html(at) and not at.camera_input and not at.image
    button(at, "Refresh status").click().run()
    assert at.session_state["fv_camera_check"] == stamp
    button(at, "Forget camera reading").click().run()
    assert "No reading" in html(at)
    button(at, "Find a product").click().run()
    assert at.toggle("production_open").value and not at.exception
    button(at, "Sign out of station").click().run()
    assert "fv_camera_check" not in at.session_state and labels(at) == {"Sign in"}


@pytest.mark.parametrize("source", ["manual", "visual"])
def test_supervisor_scoped_jump_and_history(source_app, station, source):
    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        manual_key = manual_case(engine.root, request_review=True)
        manual_case(engine.root)
        visual_key = add(engine.root)
        history.append(engine.root, history.from_batch(snapshot()))
    sign_in(at.run(), "supervisor", password)
    assert at.title[0].value == "Supervisor dashboard"
    assert {"Open manual case", "Open visual case"} <= labels(at)
    at.toggle("fv_operations_trends").set_value(True).run()
    assert at.table and "fv_history_mode" not in at.session_state
    button(at, "Open " + source + " case").click().run()
    assert not at.exception and at.selectbox("workspace_page").value == "Reports"
    assert at.subheader[0].value == ("Visual memory" if source == "visual" else "Manual cases")
    if source == "manual":
        assert at.selectbox("manual_selection").value == manual_key
    else:
        assert any(s.label == "Visual case" and s.value == visual_key for s in at.selectbox)
    assert not at.get("download_button") and "fv_dashboard_job" not in at.session_state
    button(at, "Sign out of station").click().run()
    assert visual_key not in repr(at.session_state.to_dict())


def test_stale_selection_never_lands_on_different_case(source_app, station):
    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        manual_case(engine.root, request_review=True)
        manual_case(engine.root, request_review=True)
    sign_in(at.run(), "supervisor", password)
    with access.bind(engine.root, users["supervisor"]):
        work = ops.reviews(engine.root)
        job = work.jobs[0]
        manual.remove(engine.root, job.key, job.version, confirmed=True)
    button(at, "Open manual case").click().run()
    assert any("work item changed" in s.value for s in at.warning)
    assert not at.toggle("manual_open").value and not at.exception


def test_damaged_source_does_not_hide_other_queue(source_app, monkeypatch):
    at, _ = source_app
    at.run()

    def damaged(*args):
        raise store.StorageError("private")

    monkeypatch.setattr(ops, "assignments", damaged)
    at.radio("fv_owner_dashboard").set_value("Supervision").run()
    assert any("Assignments unavailable" in s.value for s in at.warning)
    assert all("private" not in s.value for s in at.warning)
    assert "Second reviews" in [s.value for s in at.subheader] and not at.exception


def test_reader_sees_change_on_first_refresh_after_expiry(source_app, station, clock):
    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        add(engine.root)
    access.logout(access.login(engine.root, "shift-admin", password, backup=cold_pair(engine.root)))
    clock(30)
    sign_in(at.run(), "reader", password)
    assert "Changes since check" in html(at) and "Last file match" not in html(at)
    assert "Team assignments" not in [s.value for s in at.subheader]
    assert "Inspect" not in labels(at)


def test_scoped_navigation_ignores_outdated_version_at_destination(source_app, station):
    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        key = manual_case(engine.root, request_review=True)
        other = add(engine.root)
    sign_in(at.run(), "supervisor", password)
    button(at, "Reports").click().run()
    at.session_state["fv_dashboard_visual"] = "stale"
    at.session_state["fv_follow_selection"] = other
    at.session_state["fv_dashboard_manual"] = "stale"
    at.session_state["manual_jump"] = key
    at.toggle("fv_visual_open").set_value(True)
    at.toggle("manual_open").set_value(True).run()
    assert not at.exception
    assert any("Review request changed" in w.value for w in at.warning)
    assert any("Visual work item changed" in w.value for w in at.warning)
    assert not any(s.label in ("Visual case", "Manual case") for s in at.selectbox)


def test_camera_reading_only_shared_if_explicit_and_cleared_on_logout(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "operator", password)
    button(at, "Open Inspect").click().run()
    at.radio("inspect_source").set_value("Camera").run()
    at.camera_input[0].set_value(
        ("still.jpg", encoded(size=(640, 480), fmt="JPEG"), "image/jpeg")
    ).run()
    assert "fv_camera_check" not in at.session_state
    button(at, "Use reading on dashboard").click().run()
    button(at, "Overview").click().run()
    assert "640 × 480" in html(at)
    button(at, "Sign out of station").click().run()
    assert "fv_camera_check" not in at.session_state
    sign_in(at, "supervisor", password)
    assert "No reading" in html(at) and "640 × 480" not in html(at)
