"""Model Catalog interactions with temporary stations and synthetic status only."""

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_model_registry import coordinator
from test_review_app import button

from factoryvision.app import model_management_ui as ui
from factoryvision.inference import model_management as mm
from factoryvision.inference import model_registry as registry

TASK = ui.PREFIX + "task"
CASE = ui.PREFIX + "case"
FORWARD = "Switch to practice version 3"
BACK = "Restore practice version 2"


def open_center(at):
    at.selectbox("workspace_page").set_value("Model Catalog").run()
    at.toggle(ui.OPEN).set_value(True).run()
    assert not at.exception and any(w.value == "Model Management Center" for w in at.subheader)


def check(at):
    (confirm,) = [w for w in at.checkbox if "simulated target" in w.label]
    return confirm


def test_bound_results_and_compatible_export(source_app):
    at, engine = source_app
    rows = registry.registry_records(coordinator(engine.root))
    open_center(at.run())
    localized = False
    for row in rows:
        e = row.experiment
        if e.category == "metalparts" and at.selectbox[0].value == "Cashew":
            at.selectbox[0].set_value("MetalParts (experimental)").run()
            assert not at.toggle(ui.OPEN).value
            at.toggle(ui.OPEN).set_value(True).run()
        at.selectbox("catalog_model_" + e.category).set_value(e.model_id).run()
        assert not at.exception
        center_text = [w.value for w in at.text]
        assert "Artifact SHA-256 · " + e.artifact_sha256 in center_text
        assert "Partition SHA-256 · " + e.partition_sha256 in center_text
        assert "Data revision · " + (e.dataset_revision or "Unavailable") in center_text
        for metric in e.metrics:
            assert any(
                line.startswith(metric.scope) and line.endswith(str(metric.value))
                for line in center_text
            )
        if e.metrics and not localized:
            switch(at, "el")
            for metric in e.metrics:
                assert any(w.value.endswith(str(metric.value).replace(".", ",")) for w in at.text)
            switch(at, "en")
            localized = True
        if not e.metrics:
            assert any(w.value == e.missing_metrics_reason for w in at.info)
    assert localized
    at.radio(TASK).set_value(ui.COMPARE).run()
    assert not at.exception
    for raw, expected in [
        (registry.json_bytes(rows[-1]), mm.MATCH),
        (registry.json_bytes(rows[0]), mm.OTHER),
        (b"secret-test-string", mm.UNKNOWN),
    ]:
        at.file_uploader[0].set_value(("registry.json", raw, "application/json")).run()
        assert ui.RESULT not in at.session_state
        button(at, "Compare registry records").click().run()
        assert not at.exception and any(
            w.value == expected for w in list(at.warning) + list(at.success)
        )
        assert not any("secret-test-string" in w.value for w in at.text)
    switch(at, "el")
    assert any("Άγνωστα ή τροποποιημένα" in w.value for w in at.warning)
    switch(at, "en")
    assert at.session_state[ui.RESULT][1] == mm.UNKNOWN
    at.file_uploader[0].set_value(
        ("large.json", b"x" * (mm.MAX_BYTES + 1), "application/json")
    ).run()
    assert any("64 KiB" in w.value for w in at.warning)
    assert ui.RESULT not in at.session_state
    at.selectbox("catalog_model_metalparts").set_value("metalparts_autoencoder").run()
    assert at.file_uploader[0].value is None and not at.exception


def test_switch_rollback_and_clearing(source_app):
    at, _ = source_app
    open_center(at.run())
    at.radio(TASK).set_value(ui.PRACTICE).run()
    assert button(at, FORWARD).disabled
    check(at).check().run()
    initial = check(at).key
    button(at, "Reset version exercise").click().run()
    assert not check(at).value and check(at).key != initial
    check(at).check().run()
    button(at, FORWARD).click().run()
    assert at.session_state[ui.PLAN].switched and button(at, BACK).disabled
    switch(at, "el")
    assert (
        at.session_state[ui.PLAN].switched
        and button(at, "Επαναφορά δοκιμαστικής έκδοσης 2").disabled
    )
    switch(at, "en")
    check(at).check().run()
    button(at, BACK).click().run()
    assert at.session_state[ui.PLAN].restored
    assert not any(w.label in (FORWARD, BACK) for w in at.button)
    at.selectbox(CASE).set_value(mm.RESTORE).run()
    check(at).check().run()
    button(at, FORWARD).click().run()
    assert at.session_state[ui.PLAN].switched and not any(w.label == BACK for w in at.button)
    at.selectbox(CASE).set_value(mm.DATA).run()
    assert any("another data revision" in w.value for w in at.error)
    at.toggle(ui.OPEN).set_value(False).run()
    assert ui.PLAN not in at.session_state
    at.toggle(ui.OPEN).set_value(True).run()
    at.selectbox("workspace_page").set_value("Image inspection").run()
    assert not at.exception and not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    assert button(at, "Run inspection").disabled


def test_signed_in_operator_read_only_and_signout(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_center(at)
    at.radio(TASK).set_value(ui.PRACTICE).run()
    assert ui.PLAN in at.session_state
    button(at, "Sign out of station").click().run()
    assert ui.PLAN not in at.session_state
    sign_in(at, "operator", password)
    open_center(at)
    assert not at.file_uploader and not any(w.key == TASK for w in at.radio)
    assert any("require a supervisor" in w.value for w in at.caption)


def test_invalid_plan_does_not_change_the_catalog(source_app, monkeypatch):
    at, _ = source_app
    open_center(at.run())
    at.radio(TASK).set_value(ui.PRACTICE).run()
    check(at).check().run()

    def reject(*args, **kwargs):
        raise registry.RegistryInvalid()

    monkeypatch.setattr(mm, "advance", reject)
    button(at, FORWARD).click().run()
    assert ui.PLAN not in at.session_state and not at.exception
    assert any("Version check failed" in w.value for w in at.error)
