"""AI Dataset Manager in the actual workbench, with generated images only."""

from importlib.resources import files

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_builder import issue, row, sample
from test_dataset_ui import add, start
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_reinspection_ui import find
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import dataset_practice as practice
from factoryvision.inference import dataset_builder as ds


def open_task(at, task):
    at.run().selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    at.selectbox(panel.TASK).set_value(task).run()
    assert not at.exception and any(h.value == "AI Dataset Manager" for h in at.subheader)


def split_cards(at):
    return [w.proto.body for w in at.get("html") if 'class="fv-dataset-splits"' in w.proto.body]


def test_plain_text_conflicts_and_receipts_follow_the_station_palette():
    css = files("factoryvision.app").joinpath("workbench.css").read_text(encoding="utf-8")
    selector = '.st-key-fv-dataset-manager [data-testid="stText"] > span'
    assert selector in css
    rule = css.split(selector, 1)[1].split("}", 1)[0].replace(" ", "")
    assert "color:var(--fv-text)" in rule and "overflow-wrap:anywhere" in rule


def test_examples_isolated_reset_and_guard(source_app, monkeypatch):
    at, _ = source_app

    def forbidden(*args, **kwargs):
        pytest.fail("A practice split must never become a private proposal")

    monkeypatch.setattr(ds, "build", forbidden)
    open_task(at, panel.PRACTISE)
    assert not at.file_uploader and not buttons(at)
    assert all(split in split_cards(at)[0] for split in ds.SPLITS)
    assert not at.camera_input
    scenario = "fv_dataset_example_case"
    work = "fv_dataset_example_work"
    at.selectbox(scenario).set_value(practice.ITEM).run()
    assert any("Physical item crosses" in x.value for x in at.text)
    assert any("Conflicts shown 2 of 2" in x.value for x in at.error)
    assert button(at, "Record practice version 2").disabled
    assert find(at.selectbox, "Starting row").value == 5
    assert find(at.selectbox, "Destination split").value is None
    find(at.selectbox, "Starting row").set_value(6).run()
    assert find(at.selectbox, "Destination split").options == [ds.DEV]
    find(at.selectbox, "Destination split").set_value(ds.DEV).run()
    button(at, "Move linked rows").click().run()
    assert not at.error and not at.exception
    assert [r.split for r in at.session_state[work][2][-2:]] == [ds.DEV, ds.DEV]
    button(at, "Record practice version 2").click().run()
    assert any(w.value.startswith("practice-") for w in at.text)
    assert not buttons(at) and not at.file_uploader
    switch(at, "el")
    assert at.selectbox(scenario).value == practice.ITEM
    assert "Φυσικά αντικείμενα" in split_cards(at)[0]
    assert "Ανάπτυξη" in split_cards(at)[0]
    button(at, "Επαναφορά άσκησης").click().run()
    assert any("Το ίδιο φυσικό αντικείμενο" in w.value for w in at.text)
    switch(at, "en")
    at.selectbox(scenario).set_value(practice.RIGHTS).run()
    assert any("rights" in x.value for x in at.warning)
    assert work not in at.session_state and not split_cards(at)
    assert not at.file_uploader and not buttons(at)
    at.selectbox(scenario).set_value(practice.CLEAN).run()
    at.selectbox(panel.TASK).set_value(panel.BUILD).run()
    assert work not in at.session_state and "fv_dataset_draft" not in at.session_state
    assert not split_cards(at) and not at.file_uploader and not at.exception


def test_move_requires_rights_invalidates_approval_and_preserves_pending_entry(source_app):
    at, _ = source_app
    start(at.run())
    add(at)
    find(at.checkbox, "I verified the records").check().run()
    assert "Download proposal ZIP" in buttons(at)
    find(at.selectbox, "Destination split").set_value(ds.CAL).run()
    assert button(at, "Move linked rows").disabled
    find(at.checkbox, "I checked the rights").check().run()
    button(at, "Move linked rows").click().run()
    assert not find(at.checkbox, "I verified the records").value
    assert "Download proposal ZIP" not in buttons(at)
    record = at.session_state["fv_dataset_draft"][2][0].record
    assert record.split == ds.CAL
    pending = sample(170)
    find(at.file_uploader, "New approved image").set_value(("new.png", pending, "image/png")).run()
    find(at.selectbox, "Defect type").set_value("Scratch").run()
    assert not any(w.label.startswith("I verified the records") for w in at.checkbox)
    find(at.selectbox, "Destination split").set_value(ds.DEV).run()
    find(at.checkbox, "I checked the rights").check().run()
    button(at, "Move linked rows").click().run()
    assert not at.exception
    assert find(at.file_uploader, "New approved image").value.getvalue() == pending
    assert find(at.selectbox, "Defect type").value == "Scratch"
    assert at.session_state["fv_dataset_draft"][2][0].record.split == ds.DEV
    at.selectbox(panel.TASK).set_value(panel.PRACTISE).run()
    assert "fv_dataset_draft" not in at.session_state
    assert not at.file_uploader and not buttons(at)


def test_locked_split_and_duplicate_review_do_not_disappear_on_move(source_app):
    at, engine = source_app
    first = issue(engine.root, row())
    start(at.run(), first.manifest)
    assert any("internally consistent" in x.value for x in at.info)
    add(at, value=190, split=ds.EVAL)
    assert find(at.selectbox, "Destination split").options == [ds.DEV]
    find(at.selectbox, "Destination split").set_value(ds.DEV).run()
    find(at.checkbox, "I checked the rights").check().run()
    button(at, "Move linked rows").click().run()
    assert any("Review record reused" in x.value for x in at.text)
    assert any("Conflicts shown 1 of 1" in x.value for x in at.error)
    assert not any("crosses splits" in x.value for x in at.text)
    assert not buttons(at)
    assert not any(w.label.startswith("I verified the records") for w in at.checkbox)
    assert not at.exception


def review_inputs(at, head, parent):
    open_task(at, panel.REVIEW)
    assert not at.file_uploader
    at.number_input("fv_dataset_review_study").set_value(12)
    at.text_input("fv_dataset_review_head").set_value(head)
    at.text_input("fv_dataset_review_parent").set_value(parent).run()
    find(at.checkbox, "I have permission to review").check().run()
    assert not at.file_uploader
    find(at.checkbox, "Retention is permitted").check().run()


def upload_manifest(at, proposal):
    find(at.file_uploader, "Proposal for review").set_value(
        ("version.json", proposal.manifest, "application/json")
    ).run()
    assert not at.exception


def test_review_prior_versions_filter_metadata_without_images_or_exports(source_app):
    at, engine = source_app
    first = issue(engine.root, row(), days=90)
    second = issue(engine.root, row(2, split=ds.EVAL), prior=first.manifest, rights=33)
    review_inputs(at, second.version, first.version)
    upload_manifest(at, first)
    assert any("do not match" in w.value for w in at.warning)
    assert not split_cards(at)
    upload_manifest(at, second)
    assert any("Receipts match" in w.value for w in at.success)
    assert any("rights record changed" in w.value for w in at.warning)
    assert not at.image and not buttons(at)
    assert not any(b.label == "Move linked rows" for b in at.button)
    assert find(at.selectbox, "Inspect row").options == ["1", "2"]
    find(at.selectbox, "Filter by split").set_value(ds.EVAL).run()
    assert find(at.selectbox, "Inspect row").options == ["2"]
    assert any("left 1" in w.value for w in at.caption)
    find(at.selectbox, "Filter by physical item").set_value(1).run()
    assert any("No records match" in w.value for w in at.info)
    find(at.selectbox, "View through version").set_value(1).run()
    assert find(at.selectbox, "Inspect row").options == ["1"]
    assert any(second.deadline in w.value for w in at.success)
    switch(at, "el")
    assert find(at.selectbox, "Προβολή έως την έκδοση").value == 1
    assert find(at.selectbox, "Προβολή γραμμής").options == ["1"]
    assert not buttons(at) and not at.image
    at.radio("fv_reports_area").set_value("Statistics").run()
    assert not any(k.startswith("fv_dataset_") for k in at.session_state.to_dict())


@pytest.mark.parametrize("changed", ["study", "head", "parent"])
def test_changed_review_identity_clears_history_and_rights(source_app, changed):
    at, engine = source_app
    first = issue(engine.root, row())
    second = issue(engine.root, row(2), prior=first.manifest)
    review_inputs(at, second.version, first.version)
    upload_manifest(at, second)
    assert split_cards(at)
    if changed == "study":
        at.number_input("fv_dataset_review_study").set_value(77).run()
    else:
        at.text_input("fv_dataset_review_" + changed).set_value("a" * 64).run()
    assert not find(at.checkbox, "I have permission to review").value
    assert not find(at.checkbox, "Retention is permitted").value
    assert not split_cards(at) and not at.file_uploader and not at.exception


def test_operator_cannot_enter_and_logout_clears_exercise(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.PRACTISE)
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith("fv_dataset_") for k in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(w.key == panel.TASK for w in at.selectbox)
    assert not any(h.value == "AI Dataset Manager" for h in at.subheader)
