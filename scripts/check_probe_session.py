"""Opt-in Windows endurance check of the actual local synthetic Demo client."""

import argparse
import ctypes
import json
import os
import statistics
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from factoryvision.inference import capture_probe as patterns
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_report


def require(ok):
    if not ok:
        raise RuntimeError("The synthetic session stopped. No automatic retry.")


def finish(job):
    deadline = time.monotonic() + 30
    while job.snapshot().busy:
        if time.monotonic() >= deadline:
            job.cancel()
            raise TimeoutError
        time.sleep(0.01)
    view = job.snapshot()
    require(not view.problem and not view.blocked)
    return view


def handle_count():
    kernel = ctypes.windll.kernel32
    count = ctypes.c_uint32()
    require(kernel.GetProcessHandleCount(ctypes.c_void_p(-1), ctypes.byref(count)))
    return count.value


def emit(**fields):
    print(json.dumps({"source": "synthetic", "inference_executed": False, **fields}), flush=True)


def exercise(root, slots, interval):
    start = time.monotonic()
    expected = {key: patterns.measure_condition(key) for key in patterns.CONDITIONS}
    view = finish(client.CheckRun(root))
    require(not view.rows and not list(root.iterdir()))
    elapsed = []
    handles = []
    for index in range(slots):
        if index:
            time.sleep(interval)
        condition = patterns.CONDITIONS[index % len(patterns.CONDITIONS)]
        result = finish(client.CheckRun(root, view, (condition,)))
        require(len(result.current) == len(result.deliveries) == 1)
        record = result.current[0]
        require(result.rows == view.rows + (record,))
        require(record.slot == index + 1 and record.state == "succeeded" and record.charged)
        require(
            record.condition == condition and (record.luma, record.contrast) == expected[condition]
        )
        delivery = result.deliveries[0]
        require(
            delivery.slot == record.slot
            and delivery.byte_count == len(patterns.pattern_png(condition))
        )
        elapsed.append(delivery.elapsed_ns / 1e6)
        report = json.loads(probe_report.timing_json(result))
        require(report["planned"] == [condition] and len(report["requests"]) == 1)
        exported = report["requests"][0]
        require(
            exported["slot"] == record.slot
            and exported["condition"] == condition
            and exported["png_bytes"] == delivery.byte_count
            and exported["total_ns"] == delivery.elapsed_ns
        )
        view = finish(client.CheckRun(root))
        require(
            view.rows == result.rows and view.identity == result.identity and not view.deliveries
        )
        require(
            not any(t.name in ("fv-loopback", "fv-synthetic-probe") for t in threading.enumerate())
        )
        handles.append(handle_count())
        emit(
            slot=record.slot,
            condition=condition,
            observed_ms=round(elapsed[-1], 3),
            handles=handles[-1],
            elapsed_s=round(time.monotonic() - start, 2),
        )
    if slots == 64:
        try:
            client.CheckRun(root, view, ("dim",))
        except ValueError:
            pass
        else:
            raise RuntimeError("Unexpected extra admission.")
    emit(
        completed=slots,
        timing_exports_checked=slots,
        reopen_checks=slots,
        capacity_checked=slots == 64,
        elapsed_s=round(time.monotonic() - start, 2),
        median_ms=round(statistics.median(elapsed), 3),
        max_ms=round(max(elapsed), 3),
        handles_first=handles[0],
        handles_last=handles[-1],
        handles_peak=max(handles),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slots", type=int, default=64)
    parser.add_argument("--interval-seconds", type=int, default=0)
    args = parser.parse_args()
    if (
        sys.platform != "win32"
        or not 1 <= args.slots <= 64
        or not 0 <= args.interval_seconds <= 160
    ):
        parser.error("Use Windows, 1–64 slots and an interval of 0–160 seconds.")
    with (
        TemporaryDirectory(prefix="fv-demo-session-") as directory,
        TemporaryDirectory(prefix="fv-profile-") as profile,
        patch.dict(os.environ, LOCALAPPDATA=profile),
    ):
        exercise(Path(directory), args.slots, args.interval_seconds)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        emit(error="session_check_failed")
        raise SystemExit(2) from None
