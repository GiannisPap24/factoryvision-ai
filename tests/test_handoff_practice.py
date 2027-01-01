"""Fictional 6B journals can be explored but never altered by practice choices."""

import copy

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button
from test_station_center import click, open_center, tool

from factoryvision import integration_drill
from factoryvision.app import handoff_practice as ui
from factoryvision.app import language
from factoryvision.app import station_center as center

CHECK = "Check my answer"
RUN = "Run handoff simulation"
SOURCE = "fv_hc_handoff"


def choice(at):
    (widget,) = [w for w in at.radio if w.key.startswith(ui._PREFIX)]
    return widget


def scenario(at):
    return at.selectbox(ui._CASE + at.session_state[ui._RUN])


def practice(at):
    open_center(at)
    tool(at, "Recovery tests")
    assert not any((w.key or "").startswith(ui._CASE) for w in at.selectbox)
    return click(at, RUN)


def test_decisions_cover_verified_simulations():
    cases = integration_drill.report()["scenarios"]
    assert {case["scenario"] for case in cases} == set(ui.DECISIONS)
    for case in cases:
        key = case["scenario"]
        position, state = ui._checkpoint(case)
        assert state.outstanding == 1 and state.connected
        assert state.manual == state.uncertain == state.takeover == (key != "duplicate")
        assert (
            case["events"][position]["result"]
            == {
                "duplicate": "receipt_confirmed",
                "link_loss": "verified_received",
                "timeout": "verified_missing",
                "restart_unresolved": "reconciliation_blocked",
            }[key]
        )
        assert case["final"]["outstanding"] == (key == "restart_unresolved")
        assert all(e["result"] in ui._RESULTS for e in case["events"])
        decision = ui.DECISIONS[key]
        for label in (decision.evidence, *decision.choices, decision.explanation):
            assert language.translate(label) != label
        assert set(decision.choices) - {decision.answer} <= ui._HINT.keys()
    for label in (*ui._HINT.values(), *ui._RESULTS.values()):
        assert language.translate(label) != label
    with pytest.raises(ValueError):
        ui._checkpoint(dict(cases[0], events=[]))


def test_practice_never_acts_or_reuses_a_previous_answer(source_app, monkeypatch):
    at, engine = source_app
    practice(at.run())
    original = copy.deepcopy(at.session_state[SOURCE])
    assert any(e.label == "Final handoff results" for e in at.expander)

    def forbidden(*args, **kwargs):
        pytest.fail("Practice must not start another drill")

    monkeypatch.setattr(integration_drill, "report", forbidden)
    monkeypatch.setattr(center.handoff_restart, "report", forbidden)
    for key, decision in ui.DECISIONS.items():
        scenario(at).set_value(key).run()
        assert not at.exception and not at.success
        assert choice(at).value is None and button(at, CHECK).disabled
        wrong = next(action for action in decision.choices if action != decision.answer)
        choice(at).set_value(wrong).run()
        click(at, CHECK)
        assert any(w.value == ui._HINT[wrong] for w in at.warning)
        assert len([e for e in at.expander if "Remaining events" in e.label]) == 0
        choice(at).set_value(decision.answer).run()
        assert ui._ANSWER not in at.session_state and not at.success
        click(at, CHECK)
        assert at.success[0].value == decision.explanation
        assert any("Remaining events" in e.label for e in at.expander)
        assert at.session_state[SOURCE] == original
    switch(at, "el")
    assert at.success[0].value == language.translate(decision.explanation)
    assert any(w.value == "Βήμα 11 · Αποκλεισμός συνέχισης" for w in at.markdown)
    assert choice(at).value == ui.HOLD
    switch(at, "en")
    previous = scenario(at).key
    click(at, "Try again")
    assert scenario(at).key == previous and scenario(at).value == "restart_unresolved"
    assert ui._ANSWER not in at.session_state and choice(at).value is None
    assert at.session_state[SOURCE] == original and not list(engine.root.iterdir())
    tool(at, "Status")
    assert not any(k.startswith(ui._PREFIX) for k in at.session_state.to_dict())


def test_retry_failure_reset_and_account_exit(source_app, station, monkeypatch):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "admin", password)
    practice(at)

    def answer():
        choice(at).set_value(ui.WAIT).run()
        click(at, CHECK)
        assert at.success and ui._ANSWER in at.session_state

    scenario(at).set_value("restart_unresolved").run()
    choice(at).set_value(ui.HOLD).run()
    click(at, CHECK)
    previous = scenario(at).key
    assert at.success and ui._ANSWER in at.session_state
    click(at, RUN)
    assert scenario(at).value == "duplicate" and scenario(at).key != previous
    assert any(w.value == ui.DECISIONS["duplicate"].evidence for w in at.markdown)
    assert not at.success and choice(at).value is None
    answer()
    with monkeypatch.context() as m:

        def fail():
            raise OSError("private")

        m.setattr(integration_drill, "report", fail)
        click(at, RUN)
        assert SOURCE not in at.session_state and not at.success
        assert not any(k.startswith(ui._PREFIX) for k in at.session_state.to_dict())
    click(at, RUN)
    answer()
    click(at, "Clear session checks")
    assert not any(k.startswith(ui._PREFIX) for k in at.session_state.to_dict())
    tool(at, "Recovery tests")
    click(at, RUN)
    answer()
    click(at, "Back to administration")
    click(at, "Sign out of station")
    assert not any(k.startswith(ui._PREFIX) for k in at.session_state.to_dict())
