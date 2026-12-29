"""Section navigation keeps daily cases, statistics and research distinct."""

from importlib.resources import files

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_ui import add, start
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_launch_readiness import source_app as source_app
from test_lot_recurrence import series
from test_lot_recurrence_ui import register
from test_reinspection import archive
from test_reinspection_ui import find
from test_review_app import button


def area(at, name):
    at.radio("fv_reports_area").set_value(name).run()
    assert not at.exception
    return {element.value for element in at.subheader}


def test_sections_jump_to_exact_case_and_do_not_leak_drafts(source_app):
    at, engine = source_app
    key = archive(engine.root)
    start(at.run())
    assert at.radio("fv_reports_area").value == "All"
    add(at)
    titles = area(at, "Research")
    assert "Dataset builder" in titles and "Daily work" not in titles
    assert at.session_state["fv_dataset_draft"][2]
    titles = area(at, "Statistics")
    assert "Daily work" not in titles and "Dataset builder" not in titles
    assert "Root cause analysis" in titles and "Recurrence by production lot" in titles
    assert "fv_dataset_draft" not in at.session_state
    at.toggle("cause_open").set_value(True).run()
    button(at, "Open selected case").click().run()
    assert not at.exception and at.radio("fv_reports_area").value == "Daily work"
    assert find(at.selectbox, "Visual case").value == key
    titles = area(at, "All")
    assert {"Daily work", "Research reports", "Statistics"} <= titles
    area(at, "Statistics")
    button(at, "Overview").click().run()
    button(at, "Reports").click().run()
    assert at.radio("fv_reports_area").value == "All"


def test_restricted_statistics_and_research_keep_operator_limits(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    titles = area(at, "Statistics")
    assert (
        not {"Root cause analysis", "Recurrence by production lot", "Reviewer agreement"} & titles
    )
    titles = area(at, "Research")
    assert "Dataset builder" not in titles and not at.get("download_button")
    titles = area(at, "Daily work")
    assert "Inspection history" in titles and "Research reports" not in titles


def test_packaged_styles_do_not_render_raw_css_before_the_masthead():
    sheet = files("factoryvision.app").joinpath("workbench.css").read_text(encoding="utf-8").strip()
    assert sheet.startswith("<style>") and sheet.endswith("</style>")
    assert sheet.count("<style>") == sheet.count("</style>") == 1
    assert sheet.count("{") == sheet.count("}")


def test_locked_statistics_keeps_registration_during_case_selection(source_app):
    at, engine = source_app
    keys = series(engine.root)
    at.run().selectbox("workspace_page").set_value("Reports").run()
    area(at, "Statistics")
    at.toggle("cause_open").set_value(True).run()
    at.toggle("fv_lot_open").set_value(True).run()
    register(at, keys[0])
    at.toggle("fv_navigation_lock").set_value(True).run()
    assert at.radio("fv_reports_area").disabled and button(at, "Open selected case").disabled
    button(at, "Refresh analysis").click().run()
    assert not at.exception and at.radio("fv_reports_area").value == "Statistics"
    assert keys[0] in at.session_state["fv_lot_marks"][1]
    at.toggle("fv_navigation_lock").set_value(False).run()
    assert not button(at, "Open selected case").disabled
