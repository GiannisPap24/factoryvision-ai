"""Manual queue, opt-in and version-specific controls for the matte profile."""

from dataclasses import replace

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import labels, sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_metal_surface import field
from test_review_app import button
from test_root_cause_ui import reports
from test_surface_analytics import CENTER
from test_surface_annotation import annotated
from test_surface_workflow import LIMITS, activate, agree, another, latest, plate, save
from test_traceability import ITEM

from factoryvision.app import inspection_login as gate
from factoryvision.inference import inspection_access as access
from factoryvision.inference import surface_workflow as flow


def panel(at):
    at.toggle("manual_open").set_value(True).run()
    field(at.toggle, "Open quality workflow").set_value(True).run()
    assert not at.exception


def signed(at, password, role="supervisor"):
    sign_in(at.run(), role, password)
    if role != "reader":
        button(at, "Reports").click().run()
    panel(at)


def configure(at, count=1):
    field(at.selectbox, "Maximum number of marks").set_value(count).run()
    field(at.selectbox, "Maximum provisional severity").set_value("Major").run()
    field(at.selectbox, "Physical length check").set_value("Limit each trace in mm").run()
    field(at.text_input, "Maximum length per trace (mm)").set_value("10,000").run()
    assert not at.exception


def consent(at, part):
    return next(w for w in at.checkbox if part in w.label)


def select_action(at, action):
    field(at.selectbox, "Quality action").set_value(action).run()
    field(at.selectbox, "Decision basis").set_value(flow.REASONS[action][0]).run()
    assert not at.exception


def test_preview_only_mixed_language(source_app):
    at, engine = source_app
    annotated(engine.root, annotation=CENTER, production=ITEM)
    reports(at)
    panel(at)
    assert field(at.selectbox, "Maximum number of marks").value is None
    configure(at, 0)
    assert any(flow.PENDING in v.value for v in at.warning)
    assert any(flow.COUNT in v.value for v in at.warning)
    assert "Activate new rule" not in labels(at)
    switch(at, "el")
    assert any("Λείπει η ανεξάρτητη παρατήρηση" in w.value for w in at.warning)
    field(at.text_input, "Μέγιστο μήκος ανά ίχνος (mm)").set_value("0").run()
    assert not any("Λείπει η ανεξάρτητη παρατήρηση" in w.value for w in at.warning)
    assert not latest(engine.root).rules


def test_supervisor_publish_confirm_reopen_and_replace(source_app, station, tmp_path):
    at, _ = source_app
    users, password = station
    plate(tmp_path, users)
    with access.bind(tmp_path, users["supervisor"]):
        agree(tmp_path, latest(tmp_path))
    signed(at, password)
    field(at.text_input, "New instruction and revision code").set_value(LIMITS.instruction).run()
    configure(at)
    assert button(at, "Activate new rule").disabled
    consent(at, "verified this instruction").check().run()
    field(at.selectbox, "Maximum number of marks").set_value(2).run()
    assert button(at, "Activate new rule").disabled
    consent(at, "verified this instruction").check().run()
    button(at, "Activate new rule").click().run()
    assert not at.exception and flow.APPROVE in field(at.selectbox, "Quality action").options
    select_action(at, flow.APPROVE)
    assert button(at, "Record quality action").disabled
    consent(at, "applicable instruction").check().run()
    button(at, "Record quality action").click().run()
    assert not at.exception
    assert field(at.selectbox, "Quality action").options == [flow.REOPEN]
    switch(at, "el")
    assert any("Ισχύουσα ενέργεια · Έγκριση" in w.value for w in at.text)
    switch(at, "en")
    at.checkbox("manual_quality_open").check().run()
    assert any("No open quality" in v.value for v in at.info)
    at.checkbox("manual_quality_open").uncheck().run()
    field(at.toggle, "Open quality workflow").set_value(True).run()
    field(at.toggle, "Configure a replacement rule").set_value(True).run()
    field(at.text_input, "New instruction and revision code").set_value(LIMITS.instruction).run()
    assert any("unused instruction" in v.value for v in at.warning)
    field(at.text_input, "New instruction and revision code").set_value("Q-202").run()
    configure(at, 0)
    consent(at, "verified this instruction").check().run()
    button(at, "Activate new rule").click().run()
    assert not at.exception and any("historical" in v.value for v in at.warning)
    assert flow.APPROVE not in field(at.selectbox, "Quality action").options


@pytest.mark.parametrize("role", ["reader", "operator"])
def test_observers_cannot_decide(source_app, station, tmp_path, role):
    at, _ = source_app
    users, password = station
    plate(tmp_path, users)
    with access.bind(tmp_path, users["supervisor"]):
        activate(tmp_path, latest(tmp_path))
    signed(at, password, role)
    assert any("Only a supervisor" in v.value for v in at.caption)
    assert not any(v.label == "Quality action" for v in at.selectbox)
    assert not any("rule" in v.label for v in at.toggle)


def test_second_supervisor_exception_and_stale_submission(source_app, station, tmp_path):
    at, _ = source_app
    users, password = station
    plate(tmp_path, users)
    another(tmp_path, station)
    with access.bind(tmp_path, users["supervisor"]):
        case = activate(tmp_path, agree(tmp_path, latest(tmp_path)), replace(LIMITS, marks=0))
    at.run().text_input(key=gate._ALIAS).set_value("other-lead")
    at.text_input(key=gate._PASSWORD).set_value(password)
    button(at, "Sign in").click().run()
    button(at, "Reports").click().run()
    panel(at)
    select_action(at, flow.EXCEPTION)
    field(at.text_input, "Concession reference").set_value("DEV-20").run()
    consent(at, "applicable instruction").check().run()
    assert button(at, "Record quality action").disabled
    consent(at, "written concession").check().run()
    assert not button(at, "Record quality action").disabled
    with access.bind(tmp_path, users["supervisor"]):
        updated = save(tmp_path, case, flow.RETAKE)
    button(at, "Record quality action").click().run()
    assert not at.exception and any("Action not saved" in v.value for v in at.warning)
    with access.bind(tmp_path, users["supervisor"]):
        assert latest(tmp_path) == updated
