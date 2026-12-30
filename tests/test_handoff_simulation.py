"""Fictional 6B operator events, no integration endpoint."""

import json
import sqlite3
import tempfile
from contextlib import closing

import pytest

from factoryvision import integration_drill as drill
from factoryvision import readiness
from factoryvision.domain.handoff_simulation import MAX_EVENTS, State, Step, transition


def test_four_histories_are_isolated_and_the_unresolved_case_stays_manual(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    assert readiness.main(["integration"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert not list(tmp_path.iterdir())
    assert data["source"] == "synthetic"
    assert not any(
        data[k] for k in ("equipment_connected", "inference_executed", "deployment_allowed")
    )
    scenarios = {s["scenario"]: s for s in data["scenarios"]}
    assert scenarios.keys() == {"duplicate", "link_loss", "timeout", "restart_unresolved"}
    for name, row in scenarios.items():
        events = row["events"]
        assert [x["position"] for x in events] == list(range(1, len(events) + 1))
        assert [x["number"] for x in events if x["result"] == "review_requested"] == (
            [1, 2] if name == "timeout" else [1]
        )
        assert row["final"]["manual"] is (name == "restart_unresolved")
    assert scenarios["restart_unresolved"]["final"]["outstanding"] == 1
    assert scenarios["link_loss"]["events"][-1]["result"] == "duplicate_suppressed"
    assert scenarios["timeout"]["events"][-1]["result"] == "receipt_confirmed"


@pytest.mark.parametrize("event", ["disconnect", "boot", "timeout", "takeover"])
def test_uncertain_receipt_never_causes_retry_or_resume(event):
    pending = State(connected=True, manual=False, last_issued=1, outstanding=1)
    held, _ = transition(pending, Step(event, int(event == "timeout")))
    assert held.uncertain and held.manual and held.outstanding == 1
    state, _ = transition(held, Step("connect"))
    for step in (
        Step("resume"),
        Step("request_review", 2),
        Step("request_review", 1),
        Step("receipt", 1),
        Step("timeout", 1),
        Step("verified_received", 2),
    ):
        assert transition(state, step)[0] == state
    manual, _ = transition(state, Step("takeover"))
    reconciled, _ = transition(manual, Step("verified_received", 1))
    assert reconciled.manual and not reconciled.outstanding
    enabled, _ = transition(reconciled, Step("resume"))
    assert transition(enabled, Step("request_review", 1))[1] == "duplicate_suppressed"
    assert transition(enabled, Step("request_review", 3))[1] == "request_blocked"
    waiting, _ = transition(enabled, Step("request_review", 2))
    assert transition(waiting, Step("timeout", 1))[1] == "timeout_ignored"
    assert transition(waiting, Step("receipt", 1))[1] == "receipt_ignored"
    assert transition(waiting, Step("request_review", 3))[1] == "request_blocked"


@pytest.mark.parametrize(
    ("name", "number"),
    [
        ("actuate", 1),
        ("resume", 1),
        ("receipt", 0),
        ("timeout", True),
        ("request_review", MAX_EVENTS + 1),
        ([], 0),
    ],
)
def test_unrecognized_or_ill_typed_event(name, number):
    with pytest.raises(ValueError):
        Step(name, number)


def test_no_ad_hoc_events():
    with pytest.raises(ValueError):
        transition(State(), {"event": "connect"})


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM simulation WHERE position = 4",
        "UPDATE simulation SET result='receipt_confirmed' WHERE position=4",
        "UPDATE simulation SET actor='peer' WHERE position=3",
    ],
)
def test_history_damage_prevents_further_steps(sql, tmp_path):
    path = tmp_path / "log.db"
    log = drill._Journal(path)
    for step, _ in drill._START:
        log.record(step)
    with closing(sqlite3.connect(path)) as db:
        db.execute(sql)
        db.commit()
    with pytest.raises(ValueError):
        log.record(Step("boot"))
    with pytest.raises(ValueError):
        log.evidence()


def test_exclusive_log_first_step_limit_and_missing_file(tmp_path, monkeypatch):
    path = tmp_path / "log.db"
    log = drill._Journal(path)
    with pytest.raises(FileExistsError):
        drill._Journal(path)
    with pytest.raises(ValueError):
        log.record(Step("connect"))
    monkeypatch.setattr(drill, "MAX_EVENTS", 1)
    log.record(Step("boot"))
    with pytest.raises(ValueError):
        log.record(Step("connect"))
    path.unlink()
    with pytest.raises(sqlite3.OperationalError):
        log.record(Step("boot"))
    assert not path.exists()
