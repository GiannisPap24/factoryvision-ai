"""Exercise the actual workbench, including private rehearsal with generated data."""

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_builder import issue, row, sample
from test_dataset_manager_ui import open_task, upload_manifest
from test_dataset_versioning import ONE, options, seal
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_reinspection_ui import find
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import dataset_versioning_example as example
from factoryvision.app import dataset_versioning_ui as ui
from factoryvision.app import language
from factoryvision.inference import dataset_versioning as service

MODE = ui.PREFIX + "mode"
SCENARIO = ui.PREFIX + "case"
RECEIPT = "Download provenance record (JSON)"
MANIFEST = "Download reproduced manifest (JSON)"


def history(at, proposal, parent="", mode=ui.REPLAY):
    at.radio(MODE).set_value(mode).run()
    assert not at.file_uploader and not buttons(at)
    find(at.number_input, "Study code").set_value(12)
    find(at.text_input, "Current version receipt").set_value(proposal.version)
    find(at.text_input, "Parent receipt").set_value(parent).run()
    find(at.checkbox, "I have permission to review").check().run()
    assert not at.file_uploader
    find(at.checkbox, "Retention is permitted").check().run()
    upload_manifest(at, proposal)
    assert not at.exception and not buttons(at)


def fill(at, expected=None, previous=None):
    if previous:
        find(at.text_input, "Parent provenance").set_value(previous)
    if expected:
        find(at.text_input, "Target provenance").set_value(expected)
    find(at.number_input, "Current rights code").set_value(23)
    find(at.text_area, "Source, release").set_value(ONE).run()
    assert not buttons(at)
    find(at.checkbox, "I checked current").check().run()
    assert not at.exception


def test_rehearsal_is_isolated_and_translated(source_app):
    at, _ = source_app
    open_task(at, panel.VERSIONING)
    assert not at.file_uploader and not buttons(at) and not at.camera_input
    assert any("six records" in x.value for x in at.success)
    for case in example.CASES[1:]:
        at.selectbox(SCENARIO).set_value(case).run()
        assert at.warning and not at.exception and not buttons(at)
        assert not any("six records" in x.value for x in at.success)
    switch(at, "el")
    assert at.selectbox(SCENARIO).value == example.MAPPING
    assert any("Η αναπαραγωγή σταμάτησε" in x.value for x in at.warning)
    at.selectbox(SCENARIO).set_value(example.CLEAN).run()
    assert any("Και οι έξι" in x.value for x in at.success)
    assert any("Έκδοση 2" in x.proto.body and "Προσθήκες 4" in x.proto.body for x in at.get("html"))
    for name in (*example.CASES, *ui.MODES, RECEIPT, MANIFEST, panel.VERSIONING):
        assert language.GREEK[name] != name


def test_new_record_is_explicit_and_never_issues_recovered_file(source_app):
    at, engine = source_app
    first = issue(engine.root, row())
    open_task(at, panel.VERSIONING)
    history(at, first, mode=ui.RECORD)
    fill(at)
    assert not buttons(at)
    find(at.checkbox, "The custodian approved").check().run()
    assert buttons(at) == [RECEIPT]
    assert seal(engine.root, first, **options(first)).receipt in [x.value for x in at.text]
    find(at.text_area, "Source, release").set_value("7 1 4 8").run()
    assert not buttons(at) and not find(at.checkbox, "I checked current").value
    at.radio(MODE).set_value(ui.REPLAY).run()
    assert not at.file_uploader and not buttons(at)
    assert not find(at.text_input, "Current version receipt").value
    at.selectbox(panel.TASK).set_value(panel.ANALYTICS).run()
    assert not any(key.startswith(ui.PREFIX) for key in at.session_state.to_dict())


def test_independent_inputs_control_replay_and_clear_on_target_change(source_app, monkeypatch):
    at, engine = source_app
    first = issue(engine.root, row(), days=90)
    second = issue(engine.root, row(2), prior=first.manifest)
    a = seal(engine.root, first, **options(first))
    b = seal(engine.root, second, **options(second, first.version, a.receipt))
    captured = []
    original = service.delivery

    def track(root, result, **kw):
        callback = original(root, result, **kw)
        captured.append(callback())
        return callback

    monkeypatch.setattr(service, "delivery", track)
    open_task(at, panel.VERSIONING)
    history(at, second, first.version)
    fill(at, b.receipt, a.receipt)
    assert buttons(at) == [RECEIPT, MANIFEST]
    assert captured == [b.provenance, second.manifest]
    assert not at.image
    find(at.selectbox, "Version to reproduce").set_value(1).run()
    assert not buttons(at) and not find(at.text_input, "Target provenance").value
    fill(at, "a" * 64)
    assert not buttons(at) and any("blocked" in x.value for x in at.warning)
    fill(at, a.receipt)
    assert buttons(at) == [RECEIPT, MANIFEST]
    assert captured[-2:] == [a.provenance, first.manifest]
    assert any(second.deadline in x.value for x in at.caption)
    assert any("byte for byte · Records 1" in x.value for x in at.success)
    switch(at, "el")
    assert any("byte προς byte · Εγγραφές 1" in x.value for x in at.success)
    assert any("Προσθήκες 1 · Σύνολο 1" in x.proto.body for x in at.get("html"))
    assert captured[-2:] == [a.provenance, first.manifest]
    switch(at, "en")
    find(at.checkbox, "Retention is permitted").uncheck().run()
    assert not at.file_uploader and not buttons(at) and not at.exception


def test_no_actions_after_changed_rights_or_revocation(source_app):
    at, engine = source_app
    first = issue(engine.root, row())
    second = issue(engine.root, row(2), prior=first.manifest, rights=33)
    open_task(at, panel.VERSIONING)
    history(at, second, first.version)
    assert any(x.value == service.RIGHTS_ERROR for x in at.warning)
    assert not any(s.label == "Version to reproduce" for s in at.selectbox)
    find(at.text_input, "Current version receipt").set_value(first.version).run()
    assert not at.file_uploader and not buttons(at) and not at.exception


def test_long_history_keeps_selection_before_the_fold(source_app):
    at, engine = source_app
    latest = issue(engine.root, row(1, payload=sample(25)))
    for i in range(2, 8):
        parent = latest.version
        latest = issue(engine.root, row(i, payload=sample(i * 25)), prior=latest.manifest)
    open_task(at, panel.VERSIONING)
    history(at, latest, parent)
    assert find(at.expander, "Full version history")
    assert find(at.selectbox, "Version to reproduce").value == 7
    assert not buttons(at)


def test_supervisor_only_and_logout(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.VERSIONING)
    at.radio(MODE).set_value(ui.REPLAY).run()
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
