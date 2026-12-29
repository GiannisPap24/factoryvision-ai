"""Windows worker and disposable supervisor tests. No real artifacts or model services."""

import subprocess
import sys
import time
from pathlib import Path
from threading import Event

import _windows_crash_fixture as crash
import numpy as np
import pytest

from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker as worker

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Objects required")


def test_no_execution_before_claim_and_verified_cleanup(monkeypatch):
    cleaned = []
    close = worker._CaptureProcess.cleanup

    def observe(*args):
        outcome = close(*args)
        cleaned.append(outcome[:3])
        return outcome

    monkeypatch.setattr(worker._CaptureProcess, "cleanup", observe)
    monkeypatch.setattr(
        worker._CaptureProcess, "resume", lambda *a: pytest.fail("unexpected resume")
    )
    with pytest.raises(ValueError):
        worker.run("unknown", Event(), lambda: True)
    cancel = Event()
    assert worker.run("bright", cancel, lambda: False).state == "cancelled"

    def interrupt():
        cancel.set()
        return True

    assert worker.run("bright", cancel, interrupt).state == "cancelled"
    assert worker.run("bright", cancel, lambda: pytest.fail()).state == "cancelled"
    assert cleaned == [(True, True, True)] * 3


@pytest.mark.parametrize(
    ("body", "state"),
    [
        ("raise SystemExit(4)", "failed"),
        ("import sys; sys.stdout.buffer.write(b'x')", "unknown"),
        ("import sys; sys.stdout.buffer.write(b'x'*17)", "unknown"),
        ("import sys; sys.stdout.buffer.write(b'\\xff'*16)", "failed"),
        ("import time; time.sleep(8)", "timed_out"),
    ],
)
def test_bad_reply_and_timeout_never_publish_readings(body, state, monkeypatch):
    monkeypatch.setattr(worker, "_CHILD", body)
    if state == "timed_out":
        monkeypatch.setattr(worker, "_LIMITS", worker.wi.Limits(deadline_seconds=0.5))
    charges = []
    result = worker.run("reference", Event(), lambda: charges.append(1) or True)
    assert charges == [1] and result == worker.Outcome(state)


@pytest.mark.parametrize("unknown", [False, True])
def test_live_process_cancel_requires_confirmed_cleanup(monkeypatch, unknown):
    cancel = Event()
    resume = worker._CaptureProcess.resume
    cleanup = worker._CaptureProcess.cleanup
    checks = []

    def interrupt(api, thread):
        resume(api, thread)
        cancel.set()

    def verify(*args):
        outcome = cleanup(*args)
        checks.append(outcome[:3])
        return (True, False, *outcome[2:]) if unknown else outcome

    monkeypatch.setattr(worker, "_CHILD", "import time; time.sleep(8)")
    monkeypatch.setattr(worker._CaptureProcess, "resume", interrupt)
    monkeypatch.setattr(worker._CaptureProcess, "cleanup", verify)
    assert worker.run("dim", cancel, lambda: True).state == ("unknown" if unknown else "cancelled")
    assert checks == [(True, True, True)]


def test_failed_membership_blocks_resume(monkeypatch):
    monkeypatch.setattr(worker._CaptureProcess, "member", lambda *a: False)
    result = worker.run("dim", Event(), lambda: pytest.fail("unexpected dispatch"))
    assert result == worker.Outcome("failed")


# In a disposable interpreter, publish only a waitable child process reference.
# The controller never receives a job handle. The synthetic worker exits on its own
# after eight seconds even in a broken-containment test.
_DISPOSABLE = """
import sys,time
from pathlib import Path
sys.path[:0] = sys.argv[1:3]
from factoryvision.inference import probe_worker as worker, probe_service as service
worker._CHILD = 'import time; time.sleep(8)'
resume = worker._CaptureProcess.resume
launch = worker._CaptureProcess.launch_capture
def ready(api):
    Path("writing").write_text(str(api.created_process.process))
    Path("writing").rename("ready")
    time.sleep(8)
def observe_launch(api, job, condition):
    launch(api, job, condition)
    if sys.argv[4] == 'suspended':
        ready(api)
def observe_resume(api, thread):
    resume(api, thread)
    ready(api)
worker._CaptureProcess.launch_capture = observe_launch
worker._CaptureProcess.resume = observe_resume
with service.supervise(Path('probe.sqlite3'), sys.argv[3],
                       checkpoint=Path('probe.seal'), scope=service.Scope(1, ('dim',))) as owner:
    owner.submit(1,'dim')
    time.sleep(8)
"""


@pytest.mark.parametrize("phase", ["suspended", "running"])
def test_supervisor_dies_with_owned_child_no_replay(tmp_path, phase):
    path = tmp_path / "probe.sqlite3"
    seal = tmp_path / "probe.seal"
    journal_id = store.initialize(path, checkpoint=seal)
    command = [
        sys._base_executable,
        "-I",
        "-S",
        "-B",
        "-c",
        _DISPOSABLE,
        str(Path(worker.__file__).resolve().parents[2]),
        str(Path(np.__file__).resolve().parents[1]),
        journal_id,
        phase,
    ]
    api = crash.CrashAPI()
    ready = tmp_path / "ready"
    with subprocess.Popen(
        command, cwd=tmp_path, creationflags=subprocess.CREATE_NO_WINDOW
    ) as child:
        try:
            until = time.monotonic() + 10
            while not ready.exists() and child.poll() is None and time.monotonic() < until:
                time.sleep(0.01)
            assert ready.exists()
            view = api.duplicate(int(child._handle), int(ready.read_text()), 0x100000)
            try:
                assert not api.exited(view)
                child.kill()
                child.wait(timeout=3)
                assert api.exited(view, 2000)
            finally:
                assert api.close(view)
        finally:
            if child.poll() is None:
                child.kill()
    with service.supervise(
        path, journal_id, checkpoint=seal, scope=service.Scope(2, ("dim",))
    ) as owner:
        result = owner.status(1)
        assert result.state == "interrupted"
        assert result.charged == (phase == "running")
        with pytest.raises(service.Refused, match="reconciliation_required"):
            owner.submit(2, "dim")
