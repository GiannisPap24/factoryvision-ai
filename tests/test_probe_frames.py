"""Only the selected built-in PNG may enter the isolated synthetic path."""

import json
import sys
from dataclasses import replace
from threading import Event

import pytest
from test_probe_api import request
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api
from test_probe_service import finished

from factoryvision import probe_api as api
from factoryvision.inference import capture_probe as patterns
from factoryvision.inference import (
    probe_client,
    probe_report,
    probe_service,
    probe_store,
    probe_worker,
)

_PATH = "/v1/probes/1/frames/reference"


def submit(owner, body, path=_PATH, **kwargs):
    return request(owner, "POST", path, body, mime=kwargs.pop("mime", "image/png"), **kwargs)


@pytest.fixture
def journal(tmp_path):
    path = tmp_path / "synthetic.sqlite3"
    return path, probe_store.initialize(path)


def test_wrong_shape_size_type_or_mismatched_bytes_never_charge(journal, monkeypatch):
    original = patterns.pattern_png("reference")
    monkeypatch.setattr(
        patterns, "describe_input", lambda *a, **k: pytest.fail("unexpected decoding")
    )
    scope = probe_service.Scope(1, ("reference",), frames=True)
    with probe_service.supervise(*journal, scope=scope) as owner:
        for body in (
            b"",
            b"x",
            original[:-1],
            original + b"x",
            patterns.pattern_png("bright"),
            b"0" * 2048,
        ):
            assert submit(owner, body) == (400, {"error": "invalid_request"})
        assert submit(owner, original, mime="application/json")[0] == 400
        assert submit(owner, original, extra="Content-Type: image/png\r\n")[0] == 400
        assert submit(owner, original, auth="")[0] == 401
        assert submit(owner, original, size=2049)[0] == 413
        assert submit(owner, original, size=len(original) + 1)[0] == 400
        assert submit(owner, original, size=len(original) - 1)[0] == 400
        assert submit(owner, original, _PATH + "?param")[0] == 413
        assert submit(owner, original, _PATH.replace("/1/", "/2/"))[0] == 403
        assert submit(owner, original, _PATH.replace("reference", "bright"))[0] == 403
        assert request(owner)[0] == 403
        assert not owner.records()
    assert original not in journal[0].read_bytes()


def test_only_explicit_frame_grant_and_no_duplicate_dispatch(journal, monkeypatch):
    original = patterns.pattern_png("reference")
    with probe_service.supervise(*journal) as owner:
        assert submit(owner, original)[0] == 403
    for scope in (probe_service.Scope(), probe_service.Scope(1, ("reference",))):
        with probe_service.supervise(*journal, scope=scope) as owner:
            assert submit(owner, original)[0] == 403
            assert not owner.records()
    for flag in (1, "yes", None):
        with pytest.raises(probe_service.Refused):
            probe_service.Scope(1, ("dim",), frames=flag)
    with pytest.raises(probe_service.Refused):
        probe_service.Scope(frames=True)
    observed = []

    def measure(condition, cancel, charge, frame, *, deadline):
        observed.append(frame)
        assert charge()
        return probe_worker.Outcome("succeeded", patterns.measure_frame(condition, frame))

    monkeypatch.setattr(probe_worker, "run", measure)
    with probe_service.supervise(
        *journal, scope=probe_service.Scope(1, ("reference",), frames=True)
    ) as owner:
        assert submit(owner, original)[0] == 202
        record = finished(owner)
        assert record.luma == 128
        assert submit(owner, original) == (200, record.public())
        assert submit(owner, patterns.pattern_png("defocus"))[0] == 400
        assert observed == [original]
    assert original not in journal[0].read_bytes()


@pytest.mark.parametrize("condition", patterns.CONDITIONS)
def test_frame_identity_and_bounded_input_path(condition, monkeypatch):
    payload = patterns.pattern_png(condition)
    assert 0 < len(payload) <= patterns.MAX_FRAME_BYTES
    original = patterns.describe_input
    seen = []

    def observe(data, **kwargs):
        seen.append(data)
        return original(data, **kwargs)

    monkeypatch.setattr(patterns, "describe_input", observe)
    assert patterns.measure_frame(condition, payload) == pytest.approx(
        patterns.measure_condition(condition)
    )
    assert seen == [payload, payload] and seen[0] is payload
    for bad in (bytearray(payload), payload + b"0", b"", payload[::-1]):
        with pytest.raises(ValueError):
            patterns.measure_frame(condition, bad)
        with pytest.raises(ValueError):
            probe_worker.run(condition, Event(), lambda: pytest.fail("unexpected dispatch"), bad)
    assert len(seen) == 2


def test_client_sends_each_original_and_retains_no_frame(tmp_path, offline_api, monkeypatch):
    sent = []
    actual = api._call

    def observe(endpoint, method, path, body):
        if method == "POST":
            sent.append((path, body))
        return actual(endpoint, method, path, body)

    monkeypatch.setattr(api, "_call", observe)
    run = finish(probe_client.CheckRun(tmp_path, probe_client.Progress(), patterns.CONDITIONS))
    assert run.rows[-1].state == "succeeded"
    assert sent == [
        (f"/v1/probes/{i}/frames/{name}", patterns.pattern_png(name))
        for i, name in enumerate(patterns.CONDITIONS, 1)
    ]
    assert submissions(offline_api) == 5
    for _, payload in sent:
        assert repr(payload) not in repr(run)
        assert all(payload not in p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Objects required")
def test_real_child_rechecks_pipe_bytes_and_does_not_regenerate_on_mismatch(monkeypatch):
    frame = patterns.pattern_png("dim")
    write = probe_worker._CaptureProcess.write
    sent = []

    def replace_in_transit(api, payload):
        sent.append(payload)
        write(api, patterns.pattern_png("bright"))

    monkeypatch.setattr(probe_worker._CaptureProcess, "write", replace_in_transit)
    assert probe_worker.run("dim", Event(), lambda: True, frame) == probe_worker.Outcome("failed")
    assert sent == [frame]


def test_timing_export_reports_only_confirmed_observations(tmp_path, offline_api):
    first = finish(probe_client.CheckRun(tmp_path, probe_client.Progress(), ("bright",)))
    view = finish(probe_client.CheckRun(tmp_path, first, patterns.CONDITIONS))
    encoded = probe_report.timing_json(view)
    report = json.loads(encoded)
    assert report["schema"] == "synthetic-frame-timing-v1"
    assert report["source"] == "synthetic" and report["inference_executed"] is False
    assert report["planned"] == list(patterns.CONDITIONS)
    assert view.identity.encode() not in encoded and b"127.0.0.1" not in encoded
    assert all(key not in encoded for key in (b"png_data", b"token", b"filename", b"threshold"))
    assert [r["slot"] for r in report["requests"]] == [2, 3, 4, 5, 6]
    for row in report["requests"]:
        assert row["png_bytes"] == len(patterns.pattern_png(row["condition"]))
        assert row["prepare_ns"] + row["submit_ns"] + row["wait_ns"] == row["total_ns"] > 0
    assert not finish(probe_client.CheckRun(tmp_path, view)).deliveries
    assert submissions(offline_api) == 6


def test_reject_incomplete_or_unconfirmed_timing_export(tmp_path, offline_api):
    good = finish(probe_client.CheckRun(tmp_path, probe_client.Progress(), ("reference",)))
    (timing,) = good.deliveries
    for invalid in (
        replace(good, busy=True),
        replace(good, problem="unconfirmed"),
        replace(good, deliveries=()),
        replace(good, start=False),
        replace(good, start=-1),
        replace(good, attempting="reference"),
        replace(good, problem="stopped"),
        replace(good, plan=patterns.CONDITIONS),
        replace(good, plan=("bright",)),
        replace(good, deliveries=(replace(timing, slot=True),)),
        replace(good, deliveries=(replace(timing, byte_count=True),)),
        replace(good, deliveries=(replace(timing, byte_count=timing.byte_count - 1),)),
        replace(good, deliveries=(replace(timing, submit_ns=-1),)),
        replace(good, deliveries=(replace(timing, slot=2),)),
        replace(good, deliveries=(replace(timing, byte_count=2049),)),
        replace(good, rows=(probe_store.Record(1, "reference", "unknown"),)),
    ):
        with pytest.raises(ValueError):
            probe_report.timing_json(invalid)


def test_sequence_partial_reply_requires_a_consistent_stop(tmp_path, offline_api):
    complete = finish(probe_client.CheckRun(tmp_path, probe_client.Progress(), patterns.CONDITIONS))
    partial = replace(complete, rows=complete.rows[:2], deliveries=complete.deliveries[:2])
    stopped = replace(partial, problem="stopped")
    report = json.loads(probe_report.timing_json(stopped))
    assert len(report["planned"]) == 5 and len(report["requests"]) == 2
    failed = probe_store.Record(2, "dim", "failed", 1)
    ended = replace(partial, rows=(partial.rows[0], failed))
    assert json.loads(probe_report.timing_json(ended))["requests"][-1]["state"] == "failed"
    for bad in (
        partial,
        replace(ended, problem="stopped"),
        replace(complete, rows=ended.rows + complete.rows[2:]),
        replace(complete, rows=(complete.rows[1], *complete.rows[1:])),
    ):
        with pytest.raises(ValueError):
            probe_report.timing_json(bad)


def test_cancel_during_preparation_before_http_submit(tmp_path, offline_api, monkeypatch):
    started = Event()
    release = Event()

    def hold(condition):
        started.set()
        assert release.wait(5)
        return patterns.pattern_png(condition)

    monkeypatch.setattr(probe_client, "pattern_png", hold)
    job = probe_client.CheckRun(tmp_path, probe_client.Progress(), patterns.CONDITIONS)
    try:
        assert started.wait(5)
        job.cancel()
    finally:
        release.set()
    view = finish(job)
    assert view.problem == "stopped" and not view.current and not view.deliveries
    assert not submissions(offline_api)
