"""Exercise the actual Station Health Center with synthetic inputs and accounts."""

import json
from datetime import datetime, timedelta

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_builder import issue, row
from test_inspection_access import station as station
from test_inspection_access_ui import labels, sign_in
from test_inspection_backup import paths as paths
from test_language import switch
from test_launch_readiness import PAGES
from test_launch_readiness import source_app as source_app
from test_operations_ui import html
from test_recovery_status import activated as activated
from test_review_app import button
from test_update_drill import package

from factoryvision.app import recovery_ui
from factoryvision.app import station_center as center
from factoryvision.inference import inspection_access as access

ID = "b" * 64


def click(at, label):
    button(at, label).click().run(timeout=25)
    assert not at.exception
    return at


def open_center(at):
    click(at, "Station Health Center")
    assert at.title[0].value == "Station Health Center"
    return at


def tool(at, name):
    at.radio("fv_hc_tool").set_value(name).run()
    assert not at.exception


def upload(at, key, data, name="example.json"):
    at.file_uploader("fv_hc_" + key).set_value((name, data, "application/octet-stream")).run()
    assert not at.exception


def profile(expected=None):
    state = (
        "RECORD_MATCHES"
        if expected is None
        else "BASELINE_MATCHES"
        if expected == ID
        else "BASELINE_MISMATCH"
    )
    return dict(
        installation_status=state,
        baseline_id=ID,
        verified_entries=224,
        package_version_mismatches=[],
        deployment_allowed=False,
    )


def reference(at, expected=ID):
    at.text_input("fv_hc_reference").set_value(expected).run()
    click(at, "Verify installation")


def test_permission_is_bound_to_the_uploaded_manifest(source_app):
    at, engine = source_app
    a = issue(engine.root, row())
    b = issue(engine.root, row(2), prior=a.manifest)
    open_center(at.run())
    tool(at, "Data custody")
    assert at.checkbox("fv_hc_consent").disabled
    upload(at, "manifest", a.manifest)
    at.text_input("fv_hc_head").set_value(a.version)
    at.checkbox("fv_hc_consent").check().run()
    click(at, "Check proposal")
    assert at.success and at.metric[0].value == "30"
    upload(at, "manifest", b.manifest)
    assert not at.checkbox("fv_hc_consent").value and button(at, "Check proposal").disabled
    assert not at.success and "fv_hc_custody" not in at.session_state
    at.text_input("fv_hc_head").set_value(b.version)
    at.text_input("fv_hc_parent").set_value(a.version)
    at.checkbox("fv_hc_consent").check().run()
    click(at, "Check proposal")
    assert at.success and not at.get("download_button")
    at.file_uploader("fv_hc_manifest").set_value(None).run()
    assert at.checkbox("fv_hc_consent").disabled and not at.checkbox("fv_hc_consent").value
    assert not at.success and button(at, "Check proposal").disabled


def test_proposal_check_crossing_utc_midnight_is_not_reused(source_app, monkeypatch):
    at, engine = source_app
    proposal = issue(engine.root, row())
    open_center(at.run())
    tool(at, "Data custody")
    upload(at, "manifest", proposal.manifest)
    at.text_input("fv_hc_head").set_value(proposal.version)
    at.checkbox("fv_hc_consent").check().run()

    class Clock(datetime):
        offset = timedelta()

        @classmethod
        def now(cls, tz=None):
            return datetime(2030, 1, 1, 23, 59, 59, tzinfo=tz) + cls.offset

    original = center.proposal_check.report

    def cross_midnight(*args):
        result = original(*args)
        Clock.offset = timedelta(seconds=1)
        return result

    monkeypatch.setattr(center, "datetime", Clock)
    monkeypatch.setattr(center.proposal_check, "report", cross_midnight)
    click(at, "Check proposal")
    assert not at.success and "fv_hc_custody" not in at.session_state
    assert any("UTC date changed" in note.value for note in at.info)
    click(at, "Check proposal")
    assert at.success and at.session_state["fv_hc_custody"]["status"] == "RECEIPTS_MATCH"


def test_status_navigation_keeps_the_eight_workspaces(source_app, monkeypatch):
    at, engine = source_app
    monkeypatch.setattr(center.station_check, "report", profile)
    open_center(at.run())
    assert len(at.selectbox("workspace_page").options) == len(PAGES)
    assert "Record matches" in html(at) and not at.camera_input
    reference(at)
    assert "Build verified" in html(at)
    click(at, "Review operations")
    assert at.radio("fv_hc_tool").value == "Operations"
    tool(at, "Status")
    assert at.text_input("fv_hc_reference").value == ID
    reference(at, "a" * 64)
    assert "Build differs" in html(at)
    reference(at, "bad")
    assert at.error and "Build differs" not in html(at)
    click(at, "Compare releases")
    assert len(at.file_uploader) == 2
    click(at, "Back to dashboard")
    assert "Station Health Center" in labels(at)
    assert not any(key.startswith("fv_hc_") for key in at.session_state.to_dict())
    assert not list(engine.root.iterdir())


def test_uploaded_windows_exact_limit_and_redacted_export(source_app, monkeypatch):
    at, _ = source_app
    monkeypatch.setattr(center.station_check, "report", profile)
    open_center(at.run())
    reference(at)
    tool(at, "Operations")
    doc = center._sample()
    doc["build_id"] = ID
    doc["windows"] = [
        dict(sequence=1, completed=10019, failed=0, interrupted=0, unknown=0, late=501)
    ]
    upload(at, "windows", json.dumps(doc).encode())
    click(at, "Check windows")
    assert at.session_state["fv_hc_operations"]["status"] == "INVESTIGATE"
    assert "fv-hc-late" in html(at).split('aria-hidden="true">')[
        -1
    ] or '<i class="fv-hc-late"' in html(at)
    assert len(at.get("download_button")) == 2
    tool(at, "Status")
    assert "Investigate" in html(at)
    tool(at, "Operations")
    assert any("Last check this session" in c.value for c in at.caption)
    upload(at, "windows", b'{"private":"not for display"}')
    assert "fv_hc_operations" not in at.session_state
    click(at, "Check windows")
    assert at.error and "not for display" not in at.error[0].value
    assert len(at.get("download_button")) == 1
    at.selectbox("workspace_page").set_value("Image inspection").run()
    assert not at.exception and "fv_hc_approved" not in at.session_state


def test_bilingual_sample_cannot_approve_the_station(source_app):
    at, _ = source_app
    open_center(at.run())
    tool(at, "Operations")
    click(at, "Try sample incident")
    assert at.error and "No readings" in html(at)
    assert "fv_hc_operations" not in at.session_state
    assert len(at.get("download_button")) == 1
    switch(at, "el")
    assert at.title[0].value == "Κέντρο κατάστασης σταθμού"
    assert at.error[0].value == "Σε παύση"
    assert at.radio("fv_hc_tool").value == "Operations"
    switch(at, "en")
    click(at, "Clear session checks")
    assert at.radio("fv_hc_tool").value == "Status" and not at.error


def test_release_pair_exercise_and_invalidation(source_app):
    at, _ = source_app
    a = package()
    b = package({"factoryvision/new.py": b"new"})
    open_center(at.run())
    tool(at, "Releases")
    assert button(at, "Compare packages").disabled
    for name, r in (("previous", a), ("candidate", b)):
        upload(at, name, r.data, name + ".whl")
        at.text_input("fv_hc_" + name + "_pin").set_value(r.fingerprint).run()
    click(at, "Compare packages")
    assert "Rehearse update" in labels(at)
    click(at, "Rehearse update")
    assert len(at.session_state["fv_hc_drill"]) == 7
    click(at, "Check installed version")
    assert at.warning and "fv_hc_verification" in at.session_state
    at.radio("fv_hc_target").set_value("candidate").run()
    assert "fv_hc_verification" not in at.session_state
    at.text_input("fv_hc_candidate_pin").set_value("f" * 64).run()
    assert "Rehearse update" not in labels(at) and "fv_hc_drill" not in at.session_state
    click(at, "Compare packages")
    assert at.error and "Rehearse update" not in labels(at)
    click(at, "Clear session checks")
    assert "fv_hc_candidate" not in at.session_state


def test_sender_and_simulation_require_intent(source_app, monkeypatch):
    at, _ = source_app
    monkeypatch.setattr(center.station_check, "report", profile)
    open_center(at.run())
    tool(at, "Recovery tests")
    assert not at.table
    click(at, "Run handoff simulation")
    assert len(at.session_state["fv_hc_handoff"]) == 4
    click(at, "Test process interruption")
    assert len(at.session_state["fv_hc_restart"]) == 3
    assert not at.camera_input and not at.file_uploader
    assert len(at.table) == 2
    monkeypatch.setattr(
        center.station_check,
        "report",
        lambda expected: dict(profile(expected), baseline_id="a" * 64),
    )
    at.run()
    assert not at.exception and not at.table
    assert "fv_hc_handoff" not in at.session_state and "fv_hc_restart" not in at.session_state
    click(at, "Run handoff simulation")
    tool(at, "Status")
    assert "fv_hc_handoff" not in at.session_state
    click(at, "Back to dashboard")
    assert "fv_hc_handoff" not in at.session_state


@pytest.mark.parametrize("role", ["reader", "operator", "researcher", "admin", "supervisor"])
def test_scoped_tools_and_signout(source_app, station, role):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), role, password)
    if role in ("reader", "operator", "researcher"):
        assert "Station Health Center" not in labels(at)
        return
    open_center(at)
    key = "administrator" if role == "admin" else role
    assert tuple(at.radio("fv_hc_tool").options) == center._TOOLS[key]
    if role == "admin":
        tool(at, "Recovery tests")
        assert "Check proposal" not in labels(at)
        click(at, "Back to administration")
        assert "Add account" in labels(at)
    else:
        assert "Recovery status" not in at.radio("fv_hc_tool").options
        tool(at, "Data custody")
        assert "Compare packages" not in labels(at)
    click(at, "Sign out of station")
    assert labels(at) == {"Sign in"} and "fv_hc_open" not in at.session_state


def test_recovery_examples_are_isolated_and_localized(source_app, monkeypatch):
    at, engine = source_app
    monkeypatch.setattr(recovery_ui.recovery, "inspect", lambda *_: pytest.fail("live read"))
    click(open_center(at.run()), "Check recovery status")
    assert "Example only" in at.info[0].value
    assert "Check restored station" not in labels(at)
    assert not at.file_uploader and not at.get("download_button")
    at.selectbox("fv_hc_restore_example").set_value("Interrupted before activation").run()
    assert "Activation interrupted" in at.warning[0].value
    switch(at, "el")
    assert "Η ενεργοποίηση διακόπηκε" in at.warning[0].value
    assert "Όλοι ανενεργοί" in str(at.table[0].value)
    assert "Μόνο παράδειγμα" in at.info[0].value
    switch(at, "en")
    click(at, "Clear session checks")
    assert at.radio("fv_hc_tool").value == "Status"
    assert not list(engine.root.iterdir())


def test_live_restore_check_does_not_cache_results(source_app, activated, monkeypatch):
    at, engine = source_app
    dest, _, _, fp, password = activated
    engine.root = dest
    sign_in(at.run(), "admin", password)
    open_center(at)
    tool(at, "Recovery status")
    assert not at.success and not at.table
    assert not at.text_input and not at.file_uploader
    assert any("factoryvision.inspection_backup status --help" in code.value for code in at.code)
    click(at, "Check restored station")
    assert at.success[0].value == "Restore confirmed"
    assert len(at.table) == 2 and "administrator" in str(at.table[1].value)
    assert not any("shift-" in str(t.value) or fp[:16] in str(t.value) for t in at.table)
    switch(at, "el")
    assert not at.success and not at.table
    click(at, "Έλεγχος σταθμού μετά την επαναφορά")
    assert at.success[0].value == "Η επαναφορά επιβεβαιώθηκε"
    assert "Διαχειριστής" in str(at.table[1].value)
    switch(at, "en")

    def failed(*args):
        raise recovery_ui.backup.Unavailable("private")

    monkeypatch.setattr(recovery_ui.recovery, "inspect", failed)
    click(at, "Check restored station")
    assert not at.table and not at.success
    assert at.warning[0].value == "Check unavailable"
    click(at, "Sign out of station")
    assert not at.table and labels(at) == {"Sign in"}
    assert not at.code and any("private console" in note.value for note in at.markdown)


def test_cannot_invoke_tools_as_another_role(tmp_path):
    with pytest.raises(access.Denied):
        center._authorize(tmp_path, "administrator", "Releases")
    with pytest.raises(access.Denied):
        center._authorize(tmp_path, "supervisor", "Recovery tests")


def test_back_preserves_overview_mode_after_clearing_session_checks(source_app):
    at, _ = source_app
    at.run().radio("fv_owner_dashboard").set_value("Supervision").run()
    open_center(at)
    tool(at, "Operations")
    click(at, "Try sample incident")
    click(at, "Clear session checks")
    click(at, "Back to dashboard")
    assert at.radio("fv_owner_dashboard").value == "Supervision"
    assert not any(key.startswith("fv_hc_") for key in at.session_state.to_dict())


def test_supervisor_can_check_windows_and_receipts(source_app, station, monkeypatch, tmp_path):
    at, _ = source_app
    _, password = station
    a = issue(tmp_path / "offline", row())
    monkeypatch.setattr(center.station_check, "report", profile)
    sign_in(at.run(), "supervisor", password)
    open_center(at)
    reference(at)
    tool(at, "Operations")
    data = center._sample()
    data["build_id"] = ID
    data["windows"] = data["windows"][:2]
    upload(at, "windows", json.dumps(data).encode())
    click(at, "Check windows")
    assert at.success and len(at.get("download_button")) == 2
    tool(at, "Data custody")
    upload(at, "manifest", a.manifest)
    at.text_input("fv_hc_head").set_value(a.version)
    at.checkbox("fv_hc_consent").check().run()
    click(at, "Check proposal")
    assert at.success and at.metric[0].value == "30"
    at.session_state["fv_hc_checked_day"] = None
    at.run()
    assert "fv_hc_custody" not in at.session_state
    click(at, "Sign out of station")
    assert not any(key.startswith("fv_hc_") for key in at.session_state.to_dict())


def test_recheck_drops_a_previous_result_after_installation_changes(source_app, monkeypatch):
    at, _ = source_app
    monkeypatch.setattr(center.station_check, "report", profile)
    open_center(at.run())
    reference(at)
    tool(at, "Operations")
    data = center._sample()
    data["build_id"] = ID
    data["windows"] = data["windows"][:1]
    upload(at, "windows", json.dumps(data).encode())
    click(at, "Check windows")
    assert at.success
    monkeypatch.setattr(
        center.station_check,
        "report",
        lambda expected: dict(profile(expected), installation_status="PROFILE_MISMATCH"),
    )
    at.run()
    assert not at.success and "fv_hc_operations" not in at.session_state
    assert "No readings" in html(at)
    click(at, "Check windows")
    assert at.error and "On hold" in html(at)
    tool(at, "Status")
    assert at.error and "Profile mismatch" in html(at)


def test_reset_replaces_pending_reference_and_tool(source_app):
    at, _ = source_app
    open_center(at.run())
    at.text_input("fv_hc_reference").set_value("unsubmitted").run()
    click(at, "Clear session checks")
    assert at.text_input("fv_hc_reference").value == ""
    assert button(at, "Verify installation").disabled
    tool(at, "Releases")
    click(at, "Clear session checks")
    assert at.radio("fv_hc_tool").value == "Status"
    assert not at.file_uploader and button(at, "Verify installation").disabled


def test_runtime_only_after_explicit_request(source_app, monkeypatch):
    at, engine = source_app
    calls = []

    def notice_check():
        calls.append(True)
        return {
            "status": "INVENTORY_MATCH",
            "components": [
                dict(component="streamlit", expected_version="1.66.1", status="no_notice")
            ],
            "matching_notices": 0,
            "discrepancies": 0,
            "additional_distributions": 0,
            "without_notice": 1,
        }

    monkeypatch.setattr(center.runtime_notices, "report", notice_check)
    open_center(at.run())
    tool(at, "Releases")
    assert not calls and not at.table
    click(at, "Check runtime packages")
    assert calls == [True] and at.info and len(at.table) == 2
    switch(at, "el")
    assert calls == [True] and "Έλεγχος πακέτων εφαρμογής" in labels(at)
    assert "streamlit" in str(at.table[0].value) and "Χωρίς χωριστό" in str(at.table[0].value)
    switch(at, "en")
    tool(at, "Status")
    assert "fv_hc_notices" not in at.session_state and not list(engine.root.iterdir())


def test_supervisor_restart_in_both_languages(source_app):
    at, engine = source_app
    open_center(at.run())
    tool(at, "Recovery tests")
    assert not at.table
    click(at, "Test supervisor restart")
    assert len(at.session_state["fv_hc_supervisor"]) == 5 and len(at.table) == 1
    assert "two holds" in at.info[0].value
    switch(at, "el")
    assert "Δοκιμή επανεκκίνησης εποπτείας" in labels(at)
    assert "δύο παύσεις" in at.info[0].value
    switch(at, "en")
    tool(at, "Operations")
    assert "fv_hc_supervisor" not in at.session_state and not list(engine.root.iterdir())


@pytest.mark.parametrize(
    ("name", "action", "module", "key"),
    [
        ("Releases", "Check runtime packages", "runtime_notices", "notices"),
        ("Recovery tests", "Test supervisor restart", "supervisor_drill", "supervisor"),
    ],
)
def test_failed_rerun_clears_previous_result(source_app, monkeypatch, name, action, module, key):
    at, _ = source_app
    open_center(at.run())
    tool(at, name)
    click(at, action)
    assert "fv_hc_" + key in at.session_state

    def fail():
        raise OSError("private payload")

    monkeypatch.setattr(getattr(center, module), "report", fail)
    click(at, action)
    assert at.error and "private payload" not in at.error[0].value
    assert "fv_hc_" + key not in at.session_state and not at.table


def test_only_administrator_has_technical_checks_on_enrolled_station(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_center(at)
    for section in ("Status", "Operations", "Data custody"):
        tool(at, section)
        assert not labels(at) & {"Test supervisor restart", "Check runtime packages"}
    click(at, "Sign out of station")
    sign_in(at, "admin", password)
    open_center(at)
    tool(at, "Releases")
    click(at, "Check runtime packages")
    assert at.table and not at.get("download_button")
    tool(at, "Recovery tests")
    assert "Test supervisor restart" in labels(at)
    click(at, "Sign out of station")
    assert not any(key.startswith("fv_hc_") for key in at.session_state.to_dict())
