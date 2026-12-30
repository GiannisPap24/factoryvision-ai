"""Fictional operational counts, never model scores or personal data."""

import io
import json

import pytest

from factoryvision import maintenance
from factoryvision.domain import incident_brief
from factoryvision.domain import station_health as health

ID = "b" * 64
STATION = {"installation_status": "BASELINE_MATCHES", "baseline_id": ID}


def series():
    return {
        "schema": "station-windows-v1",
        "build_id": ID,
        "window_minutes": 60,
        "limits": {
            "minimum_requests": 10,
            "max_failure_bps": 1000,
            "late_after_ms": 1250,
            "max_late_bps": 500,
        },
        "windows": [
            {
                "sequence": n,
                "completed": 90,
                "failed": 10,
                "interrupted": 0,
                "unknown": 0,
                "late": 4,
            }
            for n in range(1, 4)
        ],
    }


def check(doc, station=STATION):
    return health.check(json.dumps(doc).encode(), station)


def test_equal_limits_pass_and_late_uses_only_completions():
    doc = series()
    doc["windows"][0].update(completed=100, failed=0, late=5)
    result = check(doc)
    assert result["status"] == "WITHIN_SUBMITTED_LIMITS"
    assert result["first"]["late_bps"] == 500
    assert result["latest"] == {"requests": 100, "failure_bps": 1000.0, "late_bps": 444.44}
    assert not result["deployment_allowed"] and not result["model_drift_assessed"]
    assert not result["observations_authenticated"]
    assert ID not in json.dumps(result)
    assert "- [ ]" not in incident_brief.render(result, "el")


def test_a_recovered_window_does_not_hide_an_incident():
    doc = series()
    doc["windows"][1].update(late=5, failed=11)
    result = check(doc)
    assert result["status"] == "INVESTIGATE"
    assert result["first_occurrence"] == {"failure_rate": 2, "slow_completions": 2}
    doc["windows"][0].update(interrupted=1)
    doc["windows"][1].update(unknown=1)
    doc["windows"][2].update(unknown=2)
    result = check(doc)
    assert result["status"] == "HOLD"
    assert result["first_occurrence"]["unresolved_requests"] == 2
    assert result["first_occurrence"]["interruption"] == 1


@pytest.mark.parametrize(
    "record",
    [
        {"installation_status": "RECORD_MATCHES", "baseline_id": ID},
        {"installation_status": "BASELINE_MATCHES", "baseline_id": "a" * 64},
        {"installation_status": "RECORD_UNAVAILABLE_OR_INVALID", "baseline_id": None},
    ],
)
def test_unconfirmed_build_takes_priority(record):
    result = check(series(), record)
    assert result["status"] == "HOLD"
    assert result["first_occurrence"] == {"build_unconfirmed": None}


def test_empty_window_is_not_a_healthy_zero():
    doc = series()
    doc["windows"][0].update(completed=0, failed=0, late=0)
    result = check(doc)
    assert result["status"] == "INCOMPLETE"
    assert result["first"] == {"requests": 0, "failure_bps": None, "late_bps": None}
    assert result["first_occurrence"] == {"insufficient_volume": 1}


@pytest.mark.parametrize(
    "change",
    [
        lambda doc: doc.update(extra="private"),
        lambda doc: doc.update(build_id=None),
        lambda doc: doc.update(window_minutes=False),
        lambda doc: doc["windows"][0].update(completed=1.0),
        lambda doc: doc["windows"][0].update(interrupted=-1),
        lambda doc: doc["windows"][0].update(late=91),
        lambda doc: doc["windows"][0].update(completed=1000000),
        lambda doc: doc["windows"][1].update(sequence=3),
        lambda doc: doc["windows"][0].update(operator="private"),
        lambda doc: doc.update(windows=[]),
        lambda doc: doc.update(windows=[None] * 169),
        lambda doc: doc["limits"].update(late_after_ms=0),
        lambda doc: doc["limits"].update(max_failure_bps=10001),
        lambda doc: doc["limits"].update(max_late_bps=True),
        lambda doc: doc["limits"].pop("minimum_requests"),
    ],
)
def test_reject_incomplete_or_unexpected_input(change):
    doc = series()
    change(doc)
    with pytest.raises(ValueError):
        check(doc)


def test_strict_json_and_size():
    for raw in (
        b'{"windows":[],"windows":[]}',
        b" " * (health.MAX_BYTES + 1),
        b"[" * 5000,
        b"\xff",
    ):
        with pytest.raises(ValueError):
            health.check(raw, STATION)


def test_minimal_bilingual_brief_excludes_volumes_and_identifiers():
    doc = series()
    doc["windows"][0].update(completed=0, late=0, failed=0, interrupted=1)
    doc["windows"][1].update(failed=12, unknown=2, late=7)
    result = check(doc, {**STATION, "baseline_id": None})
    for language, phrase in (("en", "supervisor"), ("el", "επόπτης")):
        brief = incident_brief.render(result, language)
        assert phrase in brief
        assert brief.count("- [ ]") == 8
        assert not any(c.isdigit() for c in brief) and ID not in brief
    result["first_occurrence"]["private"] = 1
    with pytest.raises(ValueError):
        incident_brief.render(result, "el")


def test_monitoring_cli(capsys, monkeypatch):
    assert maintenance.main(["health", "--template"]) == 0
    assert json.loads(capsys.readouterr().out) == health.template()
    monkeypatch.setattr(maintenance.station_check, "report", lambda expected: STATION)
    for count, code in [(0, 0), (1, 2)]:
        doc = series()
        doc["windows"][1].update(unknown=count)
        stream = io.TextIOWrapper(io.BytesIO(json.dumps(doc).encode()))
        monkeypatch.setattr(maintenance.sys, "stdin", stream)
        assert maintenance.main(["health", "--expected", ID, "--brief", "el"]) == code
        assert "Τοπική υπόδειξη" in capsys.readouterr().out


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["private"],
        ["health", "--template", "--brief", "el"],
        ["health", "--exp", "private"],
        ["compare", "--previous", "private"],
        ["restart", "--device", "private"],
    ],
)
def test_cli_refusals_do_not_echo_arguments(args, capsys):
    assert maintenance.main(args) == 2
    output = capsys.readouterr()
    assert not output.err and "private" not in output.out
    assert json.loads(output.out)["error"] == "CHECK_UNAVAILABLE"
