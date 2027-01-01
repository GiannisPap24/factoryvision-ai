"""Front end reviews plans and synthetic data without any live requests."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button
from test_stability import series

from factoryvision import stability as runner
from factoryvision.app import stability_ui as ui
from factoryvision.inference import stability as report

TASK = ui.PREFIX + "task"
CASE = ui.PREFIX + "example"


def show(at):
    at.selectbox("workspace_page").set_value("Synthetic demo").run()
    at.toggle(ui.OPEN).set_value(True).run()
    assert not at.exception and not at.camera_input


def test_examples_and_plans_cannot_start_worker_or_listener(source_app, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("The display must never start a stability run")

    monkeypatch.setattr(runner, "run", forbidden)
    monkeypatch.setattr(runner.api, "_serve", forbidden)
    at, _ = source_app
    show(at.run())
    assert any("scheduled checks met" in w.value for w in at.success)
    assert any("Measurements 5 · Cancellations 1" in w.value for w in at.markdown)
    (picker,) = [w for w in at.selectbox if w.label == "Inspect cycle"]
    picker.set_value(3).run()
    assert any("cancel 60 ms" in w.value for w in at.caption)
    switch(at, "el")
    assert any("Μετρήσεις 5 · Ακυρώσεις 1" in w.value for w in at.markdown)
    assert any("ακύρωση 60 ms" in w.value for w in at.caption)
    switch(at, "en")
    at.selectbox(CASE).set_value(ui.SLOW).run()
    assert any("p95 exceeded" in w.value for w in at.warning)
    at.selectbox(CASE).set_value(ui.GROWTH).run()
    assert any("memory growth exceeded" in w.value for w in at.warning)
    at.selectbox(CASE).set_value(ui.STOPPED).run()
    assert any("Stopped at cycle 3" in w.value for w in at.error)
    at.radio(TASK).set_value(ui.PLAN).run()
    at.selectbox(ui.PREFIX + "profile").set_value(ui.LONG).run()
    assert any(report.plan(report.SESSION)["plan_sha256"] == w.value for w in at.text)
    assert not at.exception and not at.file_uploader and not at.get("download_button")
    button(at, "Generate synthetic demo").click().run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    assert not at.exception


def test_review_does_not_reuse_prior_status(source_app):
    at, _ = source_app
    show(at.run())
    at.radio(TASK).set_value(ui.IMPORT).run()

    def upload(raw):
        at.file_uploader[0].set_value(("test.json", raw, "application/json")).run()
        assert not at.exception

    spec = report.plan(report.SESSION)
    upload(report.encode(spec, series(spec)))
    assert not any("scheduled checks met" in w.value for w in at.success)
    button(at, "Check stability report").click().run()
    assert not at.exception and any("Measurements 50" in w.value for w in at.markdown)
    switch(at, "el")
    assert any("Μετρήσεις 50" in w.value for w in at.markdown)
    switch(at, "en")
    upload(b'{"private":"not for display"}')
    assert not any("Measurements 50" in w.value for w in at.markdown)
    assert ui.PREFIX + "checked" not in at.session_state
    button(at, "Check stability report").click().run()
    assert any("original report" in w.value for w in at.warning)
    assert not any("not for display" in w.value for w in at.text)
    upload(b"0" * (report.MAX_BYTES + 1))
    assert any("original report" in w.value for w in at.warning)
    upload(report.encode(spec, (), "cleanup"))
    button(at, "Check stability report").click().run()
    assert any("Worker or workspace cleanup could not be confirmed" in w.value for w in at.error)
    switch(at, "el")
    assert any("αφαίρεση του προσωρινού φακέλου" in w.value for w in at.error)
    switch(at, "en")
    assert not any(w.label == "Inspect cycle" for w in at.selectbox)
    at.toggle(ui.OPEN).set_value(False).run()
    assert ui.PREFIX + "checked" not in at.session_state and not at.file_uploader
    at.selectbox("workspace_page").set_value("Model Catalog").run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    assert not at.exception


def test_role_boundary(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    show(at)
    assert ui.IMPORT in at.radio(TASK).options
    button(at, "Sign out of station").click().run()
    sign_in(at, "operator", password)
    show(at)
    assert ui.IMPORT not in at.radio(TASK).options and not at.file_uploader
