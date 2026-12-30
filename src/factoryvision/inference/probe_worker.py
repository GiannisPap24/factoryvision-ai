"""Fixed synthetic measurement in a single, owned Windows Job Object."""

import ctypes as c
import math
import os
import struct
import subprocess
import sys
import time
from ctypes import wintypes as w
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from factoryvision.inference.capture_probe import CONDITIONS, pattern_png, require_pattern
from factoryvision.robustness import windows_isolation as wi
from factoryvision.robustness.cashew_isolated_ipc import _IpcWin32, _StartupEx

_LIMITS = wi.Limits(process_mib=256, job_mib=256, deadline_seconds=5.0)
_HANDLE_LIST = 0x20002
_JOB_LIST = 0x2000D
REHEARSAL_CPU_MS = 2000
_PROCESS_TIME = 0x2
_REPLY = struct.Struct("<dd")
# The only variable argument is a validated condition. No client code, path or payload.
_CHILD = """
import struct, sys
try:
    from factoryvision.inference.capture_probe import MAX_FRAME_BYTES, measure_frame
    frame = sys.stdin.buffer.read(MAX_FRAME_BYTES + 1)
    result = measure_frame(sys.argv[1], frame)
    sys.stdout.buffer.write(struct.pack("<dd", *result))
    sys.stdout.buffer.flush()
except BaseException:
    sys.exit(31)
"""


@dataclass(frozen=True)
class Usage:
    user_cpu_ms: int
    peak_job_bytes: int


@dataclass(frozen=True)
class Outcome:
    state: str
    readings: tuple[float, float] | None = None
    cleanup_confirmed: bool = True
    usage: Usage | None = None


def execution_deadline():
    """Start the single execution window before making a durable reservation."""
    return time.monotonic() + _LIMITS.deadline_seconds


def expired(deadline):
    return time.monotonic() >= deadline


class _CaptureProcess(_IpcWin32):
    def launch_capture(self, job, condition):
        self.pipes()
        startup = _StartupEx()
        startup.startup.cb = c.sizeof(startup)
        startup.startup.flags = 0x100
        startup.startup.stdin = self.child_read
        startup.startup.stdout = startup.startup.stderr = self.child_write
        size = c.c_size_t()
        self.k.InitializeProcThreadAttributeList(None, 2, 0, c.byref(size))
        self.check(0 < size.value <= 65536, "attribute_size")
        storage = c.create_string_buffer(size.value)
        self.check(
            self.k.InitializeProcThreadAttributeList(storage, 2, 0, c.byref(size)), "attributes"
        )
        startup.attributes = c.cast(storage, c.c_void_p)
        allowed = (w.HANDLE * 2)(self.child_read, self.child_write)
        jobs = (w.HANDLE * 1)(job)
        try:
            for handle in allowed:
                self.check(self.k.SetHandleInformation(handle, 1, 1), "inherit_pipe")
            self.check(all(self.inheritable(h) for h in allowed), "child_handles")
            self.check(
                not any(self.inheritable(h) for h in (job, self.parent_read, self.parent_write)),
                "owner_handles",
            )
            # Job assignment is part of process creation, including the suspended phase.
            for attribute, handles in ((_HANDLE_LIST, allowed), (_JOB_LIST, jobs)):
                self.check(
                    self.k.UpdateProcThreadAttribute(
                        storage, 0, attribute, handles, c.sizeof(handles), None, None
                    ),
                    "launch_attributes",
                )
            roots = [
                str(Path(__file__).resolve().parents[2]),
                str(Path(np.__file__).resolve().parents[1]),
            ]
            script = "import sys\nsys.path[:0]=" + repr(roots) + "\n" + _CHILD
            exe = sys._base_executable
            command = subprocess.list2cmdline([exe, "-I", "-S", "-B", "-c", script, condition])
            env = (
                "SYSTEMROOT="
                + os.environ.get("SYSTEMROOT", "")
                + "\0OPENBLAS_NUM_THREADS=1\0OMP_NUM_THREADS=1\0\0"
            )
            self.check(
                self.k.CreateProcessW(
                    exe,
                    c.create_unicode_buffer(command),
                    None,
                    None,
                    True,
                    wi._CREATE_FLAGS | 0x80000,
                    c.create_unicode_buffer(env),
                    sys.base_prefix,
                    c.byref(startup),
                    c.byref(self.created_process),
                ),
                "create_capture",
            )
        finally:
            self.k.DeleteProcThreadAttributeList(storage)
        for handle in (self.child_read, self.child_write):
            self.close_pipe(handle)
        self.check(self.pipe_closed, "pipe_ownership")

    def result(self):
        # Called after process exit. The only possible writer is the sole job member.
        if self.exit_code(self.created_process.process) != 0:
            return Outcome("failed")
        readings = _REPLY.unpack(self.read(_REPLY.size))
        self.require_eof()
        if not all(math.isfinite(x) and 0 <= x <= 255 for x in readings):
            return Outcome("failed")
        return Outcome("succeeded", readings)


class _RehearsalProcess(_CaptureProcess):
    """Add and read back a per-process user-time cap before creating the child."""

    def configure(self, job, limits):
        super().configure(job, limits)
        info = wi._Extended()
        info.basic.flags = wi._FLAGS | _PROCESS_TIME
        info.basic.active = 1
        info.basic.process_time = REHEARSAL_CPU_MS * 10_000
        info.process_memory = limits.process_mib * wi.MIB
        info.job_memory = limits.job_mib * wi.MIB
        self.check(self.k.SetInformationJobObject(job, 9, c.byref(info), c.sizeof(info)), "set_cpu")
        actual = self.query(job, 9, wi._Extended)
        if (
            actual.basic.flags != info.basic.flags
            or actual.basic.active != 1
            or actual.basic.process_time != info.basic.process_time
            or actual.basic.job_time
            or actual.process_memory != info.process_memory
            or actual.job_memory != info.job_memory
        ):
            raise wi._Failure("cpu_verification")
        self.job = job

    def result(self):
        # Windows enforces the time cap periodically. Also reject an over-budget reply.
        ticks = self.query(self.job, 1, wi._Accounting).times[0]
        peak = self.query(self.job, 9, wi._Extended).peak_job
        if ticks < 0 or not 0 < peak <= _LIMITS.job_mib * wi.MIB:
            return Outcome("failed")
        if ticks >= REHEARSAL_CPU_MS * 10_000:
            return Outcome("timed_out")
        result = super().result()
        if result.state != "succeeded":
            return result
        return Outcome("succeeded", result.readings, usage=Usage((ticks + 9999) // 10_000, peak))


def _execute(api, job, condition, cancel, charge, deadline, frame):
    api.configure(job, _LIMITS)
    if cancel.is_set():
        return Outcome("cancelled")
    if expired(deadline):
        return Outcome("timed_out")
    api.launch_capture(job, condition)
    process = api.created_process
    if not api.member(process.process, job) or api.query(job, 1, wi._Accounting).active != 1:
        return Outcome("failed")
    if expired(deadline):
        return Outcome("timed_out")
    # The validated frame fits inside the 64 KiB pipe even while the child is suspended.
    api.write(frame)
    api.close_pipe(api.parent_write)
    api.check(api.pipe_closed, "frame_eof")
    if expired(deadline):
        return Outcome("timed_out")
    if cancel.is_set():
        return Outcome("cancelled")
    if not charge():
        return Outcome("timed_out" if expired(deadline) else "cancelled")
    if cancel.is_set():
        return Outcome("cancelled")
    if expired(deadline):
        return Outcome("timed_out")
    api.resume(process.thread)
    while not cancel.is_set():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return Outcome("timed_out")
        if api.exited(process.process, min(10, math.ceil(remaining * 1000))):
            if expired(deadline):
                return Outcome("timed_out")
            result = api.result()
            if result.state == "succeeded" and expired(deadline):
                return Outcome("timed_out")
            return result
    return Outcome("cancelled")


def run(condition, cancel, charge, frame=None, *, deadline=None, rehearsal=False):
    """Only the supervisor can commit dispatch. Never publish before confirmed cleanup."""
    limit = execution_deadline()
    deadline = limit if deadline is None else min(limit, deadline)
    if type(condition) is not str or condition not in CONDITIONS:
        raise ValueError("Invalid probe condition.")
    if frame is None:
        frame = pattern_png(condition)
    require_pattern(condition, frame)
    if expired(deadline):
        return Outcome("timed_out")
    api = _RehearsalProcess() if rehearsal else _CaptureProcess()
    job = None
    outcome = Outcome("unknown")
    try:
        job = api.create_job()
        outcome = _execute(api, job, condition, cancel, charge, deadline, frame)
    except (wi._Failure, OSError, struct.error, ValueError):
        # A broken reply, launch or resume cannot provide a confirmed measurement.
        pass
    finally:
        exited, empty, closed, _, _ = api.cleanup(job, api.created_process, bool(job))
        for handle in tuple(api.handles):
            api.close_pipe(handle)
    if not (exited and empty and closed and api.pipe_closed and not api.handles):
        return Outcome("unknown", cleanup_confirmed=False)
    return outcome
