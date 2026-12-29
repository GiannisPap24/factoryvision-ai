"""Dataset proposals in Reports. Disposable station and generated inputs only."""

from datetime import timedelta

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_builder import issue, row, sample
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_launch_readiness import source_app as source_app
from test_reinspection_ui import find
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import presentation
from factoryvision.inference import dataset_builder as ds


def start(at, prior=None):
    at.selectbox("workspace_page").set_value("Reports").run()
    at.toggle("fv_dataset_open").set_value(True).run()
    if prior:
        at.file_uploader("fv_dataset_manifest").set_value(
            ("version.json", prior, "application/json")
        ).run()
    else:
        at.radio("fv_dataset_mode").set_value("Start a new study").run()
    at.number_input("fv_dataset_study").set_value(12)
    at.number_input("fv_dataset_rights").set_value(23)
    at.selectbox("fv_dataset_days").set_value(30).run()
    find(at.checkbox, "I have separate rights").check().run()
    assert not any(w.label == "New approved image" for w in at.file_uploader)
    find(at.checkbox, "I have permission to retain").check().run()
    assert not at.exception


def add(at, n=1, *, value=70, split=ds.DEV):
    find(at.file_uploader, "New approved image").set_value(
        ("sample.png", sample(value), "image/png")
    ).run()
    find(at.selectbox, "Defect type").set_value("Dent").run()
    find(at.selectbox, "Severity").set_value("Major").run()
    for label in ("Source collection", "Physical item", "Capture group", "Review record"):
        find(at.number_input, label).set_value(n)
    find(at.selectbox, "Intended split").set_value(split)
    find(at.selectbox, "Documented reviews").set_value(ds.TWO)
    find(at.selectbox, "Prior exposure").set_value(ds.NEW).run()
    assert not at.exception
    button(at, "Add to proposal").click().run()
    assert not at.exception


def test_new_version_confirmation_is_bound_to_rows_day_and_permission(source_app, monkeypatch):
    at, _ = source_app
    start(at.run())
    add(at)
    assert "Download proposal ZIP" not in buttons(at)
    find(at.checkbox, "I verified the records").check().run()
    assert "Download proposal ZIP" in buttons(at) and "Download cumulative manifest" in buttons(at)
    later = ds._today() + timedelta(days=1)
    monkeypatch.setattr(ds, "_today", lambda: later)
    at.run()
    assert "Download proposal ZIP" not in buttons(at)
    find(at.checkbox, "I verified the records").check().run()
    add(at, 2, value=200)
    assert "Download proposal ZIP" not in buttons(at)
    find(at.checkbox, "I have separate rights").uncheck().run()
    assert not at.session_state["fv_dataset_draft"][2]
    button(at, "Discard dataset draft").click().run()
    assert not at.exception and "fv_dataset_draft" not in at.session_state


def test_conflicting_previous_groups_block_export_and_removal_recovers(source_app):
    at, engine = source_app
    first = issue(engine.root, row())
    start(at.run(), first.manifest)
    add(at, value=180, split=ds.EVAL)
    assert any("Export blocked" in w.value for w in at.error)
    assert any("Physical item crosses" in w.value for w in at.text)
    assert not any(w.label.startswith("I verified the records") for w in at.checkbox)
    find(at.selectbox, "Remove new row").set_value(2).run()
    button(at, "Remove selected row").click().run()
    assert not at.exception and not at.error
    add(at, 2, value=180, split=ds.EVAL)
    find(at.checkbox, "I verified the records").check().run()
    assert "Download proposal ZIP" in buttons(at)
    at.selectbox("workspace_page").set_value("Overview").run()
    assert not at.exception and "fv_dataset_draft" not in at.session_state


def test_invalid_manifest_is_not_a_new_study(source_app):
    at, _ = source_app
    start(at.run(), b"{}")
    assert any("manifest" in w.value for w in at.warning)
    assert not any(w.label == "New approved image" for w in at.file_uploader)


def test_signout_clears_draft_and_operator_cannot_open(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    start(at)
    add(at)
    button(at, "Sign out of station").click().run()
    assert "fv_dataset_draft" not in at.session_state
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    assert not at.exception and not any(w.key == "fv_dataset_open" for w in at.toggle)


def test_navigation_notice_includes_report_loss_with_or_without_batch():
    state = {"fv_dataset_open": True}
    assert "draft dataset" in presentation.navigation_notice(state)
    notice = presentation.navigation_notice(dict(fv_lot_marks=(1, {}), batch_report=True))
    assert "lot registrations" in notice and "completed batch" in notice
