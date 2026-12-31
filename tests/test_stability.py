"""Bounded serial schedules, imported evidence and native single-use diagnostic jobs."""

import json
import os
from dataclasses import replace
from types import SimpleNamespace

import pytest
from test_inference_rehearsal import offline_listener as offline_listener

from factoryvision import stability as runner
from factoryvision.inference import stability as report


def series(spec):
    rows = []
    for i in range(spec["cycles"]):
        cancel = i + 1 in spec["cancel_slots"]
        rows.append(
            report.Cycle(
                i + 1,
                i * spec["slot_ms"],
                1800,
                "cancelled" if cancel else "succeeded",
                95 if cancel else 220 + i,
                60 if cancel else None,
                105,
                None if cancel else 80,
                None if cancel else 16384,
                5000000 + i,
            )
        )
    return tuple(rows)


@pytest.mark.parametrize("profile", report.PROFILES)
def test_complete_series_checks_trend_and_immutable_policy(profile):
    spec = report.plan(profile)
    rows = series(spec)
    raw = report.encode(spec, rows)
    assert len(raw) < report.MAX_BYTES
    for ending in (b"", b"\n", b"\r\n"):
        parsed, observed, summary = report.review(raw + ending)
        assert spec == parsed and rows == observed
        assert summary["outcome"] == "within_budget"
        assert (
            summary["measurements"] == len(rows) * 5 // 6
            and summary["cancellations"] == len(rows) // 6
        )
        assert summary["reopened"] == len(rows) and summary["peak_job_bytes"] == 16384
        assert summary["request_ms"]["max"] == 220 + len(rows) - 1
        assert summary["host_change_bytes"] == len(rows) - 1 and summary["median_shift_ms"] > 0
    assert b"request_id" not in raw and b"token" not in raw
    for change in (
        lambda d: d.update(source="observed"),
        lambda d: d.update(path="private"),
        lambda d: d["plan"]["limits"].update(request_ms=25000),
        lambda d: d["plan"].update(runner_sha256="b" * 64),
        lambda d: d["summary"].update(measurements=True),
        lambda d: d["rows"][2].update(number=1),
        lambda d: d["rows"][0].update(host_bytes=True),
        lambda d: d["rows"][0].update(job_bytes=0),
        lambda d: d["rows"][2].update(state="succeeded"),
        lambda d: d["rows"][1].update(start_ms=1),
        lambda d: d["rows"][1].update(cancel_ms=1),
        lambda d: d["rows"][1].update(cpu_ms=2001),
        lambda d: d["rows"].pop(),
    ):
        altered = json.loads(raw)
        change(altered)
        with pytest.raises(report.Invalid):
            report.review(report._bytes(altered))


def test_deadline_is_per_terminal_reply_even_when_p95_is_fast():
    spec = report.plan(report.SESSION)
    rows = series(spec)
    slow = replace(rows[0], total_ms=13000, request_ms=12001)
    with pytest.raises(report.Invalid):
        report.encode(spec, (slow, *rows[1:]))
    raw = json.loads(report.encode(spec, rows))
    raw["rows"][0].update(total_ms=13000, request_ms=12001)
    with pytest.raises(report.Invalid):
        report.review(report._bytes(raw))


def test_noncanonical_and_untrusted_inputs():
    spec = report.plan(report.CHECK)
    raw = report.encode(spec, series(spec))
    for payload in (
        None,
        b"",
        b"\xff",
        b"null",
        b"[" * 2500 + b"]" * 2500,
        b"0" * (report.MAX_BYTES + 1),
        raw + b" ",
        raw + b"\n\n",
        b'{"source":"synthetic",' + raw[1:],
    ):
        with pytest.raises(report.Invalid):
            report.review(payload)
    with pytest.raises(report.Invalid):
        report.plan("../other")
    with pytest.raises(report.Invalid):
        report.encode(spec, (), stop="budget")
    with pytest.raises(report.Invalid):
        report.encode(spec, series(spec), stop="worker")


@pytest.mark.parametrize(
    "flag,number,values",
    [
        ("host", 2, dict(host_bytes=70 * report.MIB)),
        ("reopen", 1, dict(total_ms=3000, reopen_ms=2001)),
        ("slot", 1, dict(total_ms=10001)),
        ("cancel", 3, dict(total_ms=3000, request_ms=2100, cancel_ms=2001)),
    ],
)
def test_first_hard_limit_ends_schedule(flag, number, values):
    spec = report.plan(report.CHECK)
    rows = list(series(spec))
    rows[number - 1] = replace(rows[number - 1], **values)
    partial = tuple(rows[:number])
    assert report.violations((), spec) == []
    raw = report.encode(spec, partial, stop="budget")
    assert report.review(raw)[-1]["flags"] == [flag]
    for wrong in [tuple(rows), partial]:
        with pytest.raises(report.Invalid):
            report.encode(spec, wrong)


class Clock:
    def __init__(self):
        self.now = 0
        self.extra = 0

    def sleep(self, seconds):
        self.now += round(seconds * 1e9) + self.extra

    def monotonic_ns(self):
        return self.now


@pytest.fixture
def simulated(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(runner, "time", clock)

    def cycle(cancel):
        clock.sleep(2)
        return (
            ("cancelled", 100, 60, 100, None, None)
            if cancel
            else ("succeeded", 500, None, 110, 80, 9000)
        )

    monkeypatch.setattr(runner, "_cycle", cycle)
    monkeypatch.setattr(runner, "_sample", lambda: 70 * report.MIB)
    return clock


def test_print_plan_first_and_exact_confirmation(simulated, capsys):
    assert runner.main(["session"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert simulated.now == 0
    assert runner.main(["check", "--approved-plan", spec["plan_sha256"]]) == 2
    assert not capsys.readouterr().out and simulated.now == 0
    assert runner.main(["session", "--approved-plan", spec["plan_sha256"]]) == 0
    _, rows, summary = report.review(capsys.readouterr().out.encode())
    assert len(rows) == 60 and summary["outcome"] == "within_budget"
    assert rows[-1].start_ms == 1770000 and simulated.now == 1772 * 10**9
    simulated.extra = 2 * 10**9
    assert runner.main(["session", "--approved-plan", spec["plan_sha256"]]) == 1
    assert report.review(capsys.readouterr().out.encode())[-1]["stop"] == "schedule"


def test_overrun_and_truncated_run(simulated, monkeypatch):
    spec = report.plan("check")
    orig = runner._cycle

    def slow(cancel):
        simulated.sleep(10)
        return orig(cancel)

    monkeypatch.setattr(runner, "_cycle", slow)
    raw = runner.run("check", spec["plan_sha256"])
    assert report.review(raw)[2]["flags"] == ["slot"]
    assert simulated.now == 12 * 10**9


@pytest.mark.parametrize(
    "failure,expected",
    [
        (runner._Stop("timeout"), "timeout"),
        (KeyboardInterrupt(), "interrupted"),
        (OSError("private"), "station"),
    ],
)
@pytest.mark.parametrize("uncertain", [True, False])
def test_abort_without_retry_cleanup_takes_precedence(
    simulated, monkeypatch, failure, expected, uncertain
):
    calls = []

    def abort(cancel):
        calls.append(cancel)
        raise failure

    monkeypatch.setattr(runner, "_cycle", abort)
    monkeypatch.setattr(
        runner.probe_service, "cleanup_uncertain", lambda: bool(uncertain and calls)
    )
    raw = runner.run("check", report.plan("check")["plan_sha256"])
    assert b"private" not in raw and calls == [False]
    _, rows, stats = report.review(raw)
    assert not rows and stats["stop"] == ("cleanup" if uncertain else expected)
    assert stats["request_ms"] is None and stats["max_cpu_ms"] is None


@pytest.mark.parametrize(
    "state,expected",
    [
        ("late", "timeout"),
        ("timed_out", "timeout"),
        ("failed", "worker"),
        ("succeeded", "cancel"),
        ("unknown", "cleanup"),
    ],
)
def test_terminal_reply_checked_after_blocking_read(simulated, state, expected):
    def status():
        simulated.sleep(12.001 if state == "late" else 0.1)
        return 200, dict(
            request_id="fake",
            state="succeeded" if state == "late" else state,
            dispatch_possible=True,
            reconciliation_required=state == "unknown",
        )

    channel = SimpleNamespace(
        policy=lambda: (
            200,
            {"source": "synthetic", "inference_executed": False, **runner.api.rehearsal.policy()},
        ),
        submit=lambda: (202, {}),
        cancel=lambda: (202, {}),
        status=status,
        receipt=SimpleNamespace(request_id="fake"),
    )
    with pytest.raises(runner._Stop, match=expected):
        runner._request(channel, None, expected == "cancel")


@pytest.mark.skipif(os.name != "nt", reason="Windows jobs and memory readings")
def test_disposable_single_requests_and_status_only_reopen(offline_listener):
    # Existing in-memory 6A.20 HTTP fixture. Never bind a socket or start a timed schedule.
    result = runner._cycle(False)
    assert result[0] == "succeeded" and result[2] is None
    assert 0 < result[-1] <= 256 * report.MIB and runner._sample() > 0
    stopped = runner._cycle(True)
    assert (
        stopped[0] == "cancelled" and 0 < stopped[2] <= stopped[1] and stopped[-2:] == (None, None)
    )
