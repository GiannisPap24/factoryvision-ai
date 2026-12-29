"""End-to-end station handovers, generated RGB crops, no model access."""

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_blind_review import assign, participants, save
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_launch_readiness import source_app as source_app
from test_reinspection import archive
from test_reinspection_ui import find
from test_review_app import button

from factoryvision.app import inspection_login as gate
from factoryvision.inference import blind_review as blind
from factoryvision.inference import inspection_access as access


def enter(at, number, password):
    at.checkbox("fv_blind_mode").check()
    at.text_input(gate._ALIAS).set_value(f"review-{number}")
    at.text_input(gate._PASSWORD).set_value(password)
    button(at, "Sign in").click().run()
    assert not at.exception and at.title[0].value == "Blind review"
    assert password not in repr(at.session_state.to_dict())
    assert not at.file_uploader and not at.get("download_button")
    assert len(at.image) == 1
    assert not any(w.key == "workspace_page" for w in at.selectbox)


def out(at):
    button(at, "Sign out of station").click().run()
    assert not at.exception and not at.checkbox("fv_blind_mode").value
    assert "blind_receipt" not in at.session_state and "blind_skipped" not in at.session_state


def text(at):
    return " ".join(x.value for rows in (at.markdown, at.caption, at.info, at.text) for x in rows)


def prepare(at, defect):
    find(at.selectbox, "Defect type").set_value(defect).run()
    find(at.selectbox, "Severity").set_value("Major").run()
    assert button(at, "Commit observation").disabled
    find(at.checkbox, "I have not seen").check().run()
    find(at.checkbox, "Commit my observation").check().run()
    assert not button(at, "Commit observation").disabled


def test_supervisor_to_two_separate_sessions_and_report(source_app, station):
    at, engine = source_app
    users, password = station
    participants(engine.root, station)
    with access.bind(engine.root, users["operator"]):
        key = archive(engine.root)
    sign_in(at.run(), "supervisor", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.toggle("fv_visual_open").set_value(True).run()
    find(at.toggle, "Blind review request").set_value(True).run()
    assert button(at, "Request blind review").disabled
    find(at.checkbox, "I may share this crop").check().run()
    button(at, "Request blind review").click().run()
    assert not at.exception and "Awaiting review" in text(at)
    out(at)
    for n, defect in enumerate(("Crack", "Dent"), 1):
        enter(at, n, password)
        assert all(word not in text(at) for word in (key, "shift-", "Crack", "Saved model"))
        prepare(at, defect)
        button(at, "Commit observation").click().run()
        assert not at.exception and at.success and "Saved model" not in text(at)
        find(at.toggle, "Check for completed").set_value(True).run()
        if n == 1:
            assert "Evidence stays hidden" in text(at) and "Saved model" not in text(at)
        else:
            assert "Crack" in text(at) and "Dent" in text(at)
            assert "Saved model" in text(at) and "review-1" not in text(at)
        button(at, "Next blind review").click().run()
        assert "No eligible crops" in text(at)
        out(at)
    sign_in(at, "supervisor", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.toggle("fv_blind_report").set_value(True).run()
    assert "Disagreement · 1/1 (100.0%)" in text(at)
    assert "Defect type differs" in text(at) and key in text(at)


def test_skips_survive_changes_only_during_session(source_app, station):
    at, engine = source_app
    users, password = station
    _, other = participants(engine.root, station)
    assign(engine.root, users)
    enter(at.run(), 1, password)
    with access.bind(engine.root, other):
        save(engine.root, blind.offer(engine.root))
    button(at, "Skip this crop").click().run()
    button(at, "Refresh blind queue").click().run()
    assert "No eligible crops" in text(at)
    out(at)
    enter(at, 1, password)


def test_changed_selection_does_not_transfer_an_answer(source_app, station):
    at, engine = source_app
    users, password = station
    _, other = participants(engine.root, station)
    key = assign(engine.root, users)
    enter(at.run(), 1, password)
    prepare(at, "Dent")
    with access.bind(engine.root, other):
        save(engine.root, blind.offer(engine.root))
    button(at, "Commit observation").click().run()
    assert "No observation saved" in at.warning[0].value
    assert find(at.selectbox, "Defect type").value is None
    with access.bind(engine.root, users["supervisor"]):
        assert blind.results(engine.root)[key].outcome == blind.PENDING


def test_failed_retry_stays_blind(source_app, station):
    at, engine = source_app
    users, password = station
    participants(engine.root, station)
    assign(engine.root, users)
    at.run().checkbox("fv_blind_mode").check().run()
    at.text_input(gate._ALIAS).set_value("review-1")
    at.text_input(gate._PASSWORD).set_value("wrong")
    button(at, "Sign in").click().run()
    assert at.error and at.checkbox("fv_blind_mode").value
    assert not at.text_input(gate._PASSWORD).value
    at.text_input(gate._ALIAS).set_value("review-1")
    at.text_input(gate._PASSWORD).set_value(password)
    button(at, "Sign in").click().run()
    assert at.title[0].value == "Blind review" and at.image
    out(at)
