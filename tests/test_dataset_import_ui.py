"""Exercise the bulk preview in the workbench with generated data only."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_manager_ui import open_task
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import dataset_import_ui as view
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_import as bulk

ADD = "Import into practice session"
AGAIN = "Check another batch"
RESET = "Reset import practice"


def rows(at):
    assert not at.exception
    return next(x.proto.body for x in at.get("html") if "fv-import-rows" in x.proto.body)


def file(data):
    return ("private-name.png", data, "image/png")


def test_bulk_examples_are_session_only_and_preserve_the_group_counts(source_app, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("No study access during bulk practice")

    monkeypatch.setattr(ds, "build", forbidden)
    monkeypatch.setattr(ds, "candidate", forbidden)
    at, _ = source_app
    open_task(at, panel.BULK)
    assert not buttons(at) and not at.camera_input
    assert "Files 6 · Sources 2 · Distinct parents 4" in at.success[0].value
    assert "FV-01" in rows(at) and "Parent 1001" in rows(at)
    at.selectbox(view._INPUT).set_value(bulk.MIXED).run()
    assert button(at, ADD).disabled and view._LEDGER not in at.session_state
    assert rows(at).count(bulk.DUPLICATE) == 2 and len(at.image) == 1
    switch(at, "el")
    assert rows(at).count(language.GREEK[bulk.DUPLICATE]) == 2
    assert button(at, language.GREEK[ADD]).disabled
    assert at.selectbox(view._INPUT).value == bulk.MIXED
    at.selectbox(view._INPUT).set_value(bulk.FIRST).run()
    button(at, language.GREEK[ADD]).click().run()
    assert not at.exception and not at.file_uploader and not at.image
    assert len(at.session_state[view._LEDGER]) == 6
    switch(at, "en")
    button(at, AGAIN).click().run()
    assert at.selectbox(view._INPUT).value == bulk.SECOND
    button(at, ADD).click().run()
    assert rows(at).count("Imported for practice") == 12
    assert len(at.session_state[view._LEDGER]) == 12
    button(at, RESET).click().run()
    assert view._LEDGER not in at.session_state
    assert at.selectbox(view._INPUT).value == bulk.FIRST
    assert not button(at, ADD).disabled
    at.selectbox(panel.TASK).set_value(panel.BUILD).run()
    assert not any(key.startswith(view._PREFIX) for key in at.session_state.to_dict())
    assert "fv_dataset_draft" not in at.session_state


def test_uploaded_selection_is_checked_as_a_whole_before_session_change(source_app):
    at, _ = source_app
    open_task(at, panel.BULK)
    at.selectbox(view._INPUT).set_value(view.MANUAL).run()
    assert buttons(at) == ["Download 12 generated images (ZIP)"] and not at.image
    assert not at.file_uploader
    at.number_input(view._EXPECTED).set_value(3).run()
    first, second, third = bulk.example(bulk.FIRST)[:3]
    at.file_uploader[0].set_value([file(first), file(b"unknown"), file(third)]).run()
    assert bulk.UNKNOWN in rows(at) and "private-name" not in rows(at)
    assert button(at, ADD).disabled
    at.file_uploader[0].set_value([file(first), file(second)]).run()
    assert any("Expected 3 files · Received 2" in e.value for e in at.error)
    assert not any(b.label == ADD for b in at.button)
    assert view._LEDGER not in at.session_state and not at.image
    at.number_input(view._EXPECTED).set_value(2).run()
    assert not at.file_uploader[0].value
    at.file_uploader[0].set_value([file(first), file(second)]).run()
    assert not button(at, ADD).disabled
    original_key = button(at, ADD).key
    at.file_uploader[0].set_value([file(second), file(first)]).run()
    assert button(at, ADD).key != original_key
    button(at, ADD).click().run()
    assert not at.file_uploader and not at.image and not at.exception
    assert not any(k.startswith(view._FILES) for k in at.session_state.to_dict())
    old = at.session_state[view._LEDGER]
    assert [r.sample.number for r in old] == [2, 1]
    button(at, AGAIN).click().run()
    at.selectbox(view._INPUT).set_value(view.MANUAL).run()
    at.number_input(view._EXPECTED).set_value(2).run()
    assert not at.file_uploader[0].value
    at.file_uploader[0].set_value([file(first), file(third)]).run()
    assert bulk.PREVIOUS in rows(at) and button(at, ADD).disabled
    assert at.session_state[view._LEDGER] == old
    at.file_uploader[0].set_value([file(third)] * 13).run()
    assert any(e.value == bulk.COUNT for e in at.error)
    assert not any(b.label == ADD for b in at.button)
    assert at.session_state[view._LEDGER] == old
    at.number_input(view._EXPECTED).set_value(1).run()
    at.file_uploader[0].set_value([file(b"other")]).run()
    assert not at.image and button(at, ADD).disabled
    at.radio("fv_reports_area").set_value("Statistics").run()
    assert not at.exception
    assert not any(key.startswith(view._PREFIX) for key in at.session_state.to_dict())


def test_supervisor_only_and_session_reset(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.BULK)
    button(at, ADD).click().run()
    assert not at.exception and len(at.session_state[view._LEDGER]) == 6
    button(at, "Sign out of station").click().run()
    assert not any(key.startswith(view._PREFIX) for key in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
    assert not any(b.label == ADD for b in at.button)


def test_all_bulk_failures_have_greek_labels():
    for value in (
        bulk.COUNT,
        bulk.HISTORY,
        bulk.TOTAL,
        bulk.NORMALIZED,
        bulk.BLOCKED,
        bulk.READY,
        bulk.SIZE,
        bulk.INVALID,
        bulk.UNKNOWN,
        bulk.TOO_LARGE,
        bulk.PREVIOUS,
        bulk.DUPLICATE,
        bulk.REJECTED,
        view.MANUAL,
        *bulk.EXAMPLES,
    ):
        assert language.GREEK[value] != value
