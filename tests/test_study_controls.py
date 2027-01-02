"""Fixed Windows probes only. Verification must never launch a process."""

import os
import threading
from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace

import pytest

from factoryvision import readiness
from factoryvision.domain import scratch_study
from factoryvision.domain.training_sources import canonical, fingerprint
from factoryvision.inference import study_controls as guards


def _observations():
    return [
        {
            "name": s.name,
            "observed": s.reason,
            "elapsed_us": us,
            "peak_process_commit_bytes": 87 * 2**20 if s.name == "control" else 7340032,
        }
        for s, us in zip(guards._STEPS, [101000, 43000, 368000, 261000, 49000], strict=True)
    ]


def _report():
    return guards._complete(guards.plan(), _observations())


def _main(capsys, *options):
    import json

    rc = readiness.main(["study-controls", *options])
    return rc, json.loads(capsys.readouterr().out)


@pytest.mark.skipif(os.name != "nt", reason="Real Windows job accounting")
def test_windows_control_denial_recovery_and_offline_verification(monkeypatch, capsys):
    code, prepared = _main(capsys)
    assert code == 0 and prepared == guards.plan()
    assert prepared["recipe"]["protocol_sha256"] == scratch_study.plan()["protocol_sha256"]
    assert prepared["recipe_sha256"] == fingerprint(prepared["recipe"])
    code, report = _main(capsys, "--run-recipe", prepared["recipe_sha256"])
    assert code == 0 and report["status"] == "REHEARSED" and report["exit_and_cleanup_confirmed"]
    assert [r["observed"] for r in report["observations"]] == [
        "allocation_succeeded",
        "allocation_denied",
        "wall_clock_deadline",
        "cancelled",
        "completed",
    ]
    assert all(r["peak_process_commit_bytes"] > 0 for r in report["observations"])
    assert report["observations"][2]["elapsed_us"] >= 350000
    assert 250000 <= report["observations"][3]["elapsed_us"] < 3000000
    assert not any(
        report[k]
        for k in (
            "study_limits_verified",
            "model_loaded",
            "data_access_granted",
            "training_allowed",
            "deployment_allowed",
        )
    )
    monkeypatch.setattr(guards, "_probe", lambda *a: pytest.fail("No probes for record checks"))
    monkeypatch.setattr(readiness.sys, "stdin", SimpleNamespace(buffer=BytesIO(canonical(report))))
    code, verified = _main(capsys, "--verify-stdin", report["report_sha256"])
    assert code == 0 and verified["status"] == "RECORD_MATCHES"
    assert not verified["probes_repeated"] and not verified["study_limits_verified"]


def test_unknown_or_ambiguous_request_never_launches(monkeypatch, capsys):
    monkeypatch.setattr(guards, "_probe", lambda *a: pytest.fail("Invalid dispatch"))
    key = guards.plan()["recipe_sha256"]
    for args in [
        ("--run-recipe", "a" * 64),
        ("--verify-stdin", "private"),
        ("--run-recipe", key, "--run-recipe", key),
        ("--run-recipe", key, "--verify-stdin", key),
        ("--run-recipe", key, "--seconds", "600"),
        ("--run", key),
    ]:
        assert _main(capsys, *args) == (
            2,
            {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False},
        )
    monkeypatch.setattr(guards, "os", SimpleNamespace(name="posix"))
    rc, result = _main(capsys, "--run-recipe", key)
    assert rc == 2 and result["reason"] == "windows_required"
    monkeypatch.setattr(guards, "os", SimpleNamespace(name="nt"))
    with guards._busy:
        assert guards.run(key)["reason"] == "busy"


@pytest.mark.parametrize(
    "reason",
    [
        "unconfirmed",
        "exception",
        "mismatch",
        "early_cancel",
        "missing_peak",
        "timing",
        "low",
        "ambiguous",
    ],
)
def test_stop_first_fault_never_pass_partial_or_restart_uncertain(monkeypatch, reason):
    calls = []

    def probe(supervisor, case, step):
        calls.append(case)
        row = dict(
            case=case,
            outcome=step.outcome,
            reason=step.reason,
            reserved=len(calls),
            charged=len(calls),
            model_execution="not_run",
            membership_verified=True,
            assigned=True,
            resumed=True,
            limits_verified=True,
            exit_confirmed=True,
            handles_closed=True,
            job_empty_confirmed=True,
            peak_process_commit=_observations()[len(calls) - 1]["peak_process_commit_bytes"],
            elapsed_seconds=_observations()[len(calls) - 1]["elapsed_us"] / 1e6,
        )
        if step.name == "control" and reason == "low":
            row["peak_process_commit"] = 7 * 2**20
        if step.name == "memory":
            if reason == "ambiguous":
                row["peak_process_commit"] = 100 * 2**20
            if reason == "unconfirmed":
                row["job_empty_confirmed"] = False
            if reason == "exception":
                raise OSError("private")
            if reason == "mismatch":
                row["reason"] = "allocation_succeeded"
            if reason == "missing_peak":
                row["peak_process_commit"] = 0
            if reason == "timing":
                row["elapsed_seconds"] = 3.1
        if step.name == "cancel" and reason == "early_cancel":
            row["resumed"] = False
        return SimpleNamespace(**row)

    monkeypatch.setattr(guards, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(guards, "_probe", probe)
    monkeypatch.setattr(guards, "_unconfirmed", threading.Event())
    key = guards.plan()["recipe_sha256"]
    result = guards.run(key)
    assert len(calls) == {"early_cancel": 4, "low": 1}.get(reason, 2)
    assert result["status"] == "STOPPED" and "private" not in str(result)
    assert "observations" not in result and "report_sha256" not in result
    assert not guards._busy.locked()
    if reason in ("unconfirmed", "exception"):
        assert guards.run(key)["reason"] == "cleanup_unconfirmed" and len(calls) == 2
    else:
        assert not guards._unconfirmed.is_set()


def test_bound_record_rejects_rewritten_semantics_and_bad_input():
    original = _report()
    for change in [
        lambda d: d.update(training_allowed=True),
        lambda d: d.update(study_limits_verified=True),
        lambda d: d.update(exit_and_cleanup_confirmed=False),
        lambda d: d.update(notes="private"),
        lambda d: d["recipe"].update(protocol_sha256="b" * 64),
        lambda d: d["observations"].pop(),
        lambda d: d["observations"].reverse(),
        lambda d: d["observations"][1].update(observed="allocation_succeeded"),
        lambda d: d["observations"][0].update(peak_process_commit_bytes=7 * 2**20),
        lambda d: d["observations"][1].update(peak_process_commit_bytes=100 * 2**20),
        lambda d: d["observations"][2].update(elapsed_us=349999),
        lambda d: d["observations"][3].update(elapsed_us=1),
        lambda d: d["observations"][4].update(peak_process_commit_bytes=True),
    ]:
        report = deepcopy(original)
        change(report)
        report.pop("report_sha256")
        digest = fingerprint(report)
        with pytest.raises(ValueError):
            guards.verify(BytesIO(canonical({**report, "report_sha256": digest})), digest)
    for raw in [b"{}", b'{"a":1,"a":2}', b"[]", b" " * (guards._LIMIT + 1), canonical(original)]:
        with pytest.raises(ValueError):
            guards.verify(BytesIO(raw), "c" * 64)
