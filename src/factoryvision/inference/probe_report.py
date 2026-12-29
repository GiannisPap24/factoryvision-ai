"""A session-only timing report for synthetic requests with a confirmed response."""

import json

from factoryvision.inference import probe_store
from factoryvision.inference.capture_probe import CONDITIONS, MAX_FRAME_BYTES, pattern_png
from factoryvision.inference.probe_client import Progress


def timing_json(view: Progress) -> bytes:
    """Whitelist the fields that can leave the Demo via explicit download."""
    if (
        view.busy
        or view.blocked
        or view.attempting
        or type(view.start) is not int
        or not 0 <= view.start < len(view.rows)
        or view.remaining < 0
        or view.problem not in ("", "stopped")
        or any(
            row.slot != i or row.state not in probe_store.TERMINAL
            for i, row in enumerate(view.rows, 1)
        )
        or len(view.current) != len(view.deliveries)
        or type(view.plan) is not tuple
        or len(view.deliveries) > len(view.plan)
        or not (view.plan == CONDITIONS or len(view.plan) == 1 and view.plan[0] in CONDITIONS)
    ):
        raise ValueError("No complete synthetic timing observations.")
    # The worker stops at the first non-success. Only an explicit stop between
    # requests can truncate an otherwise successful sequence.
    partial = len(view.current) < len(view.plan)
    stop_expected = partial and view.current[-1].state == "succeeded"
    if (view.problem == "stopped") != stop_expected or any(
        row.state != "succeeded" for row in view.current[:-1]
    ):
        raise ValueError("Inconsistent synthetic sequence ending.")
    observed = []
    for index, (row, timing) in enumerate(zip(view.current, view.deliveries, strict=True)):
        if (
            type(timing.slot) is not int
            or row.slot != timing.slot
            or row.condition != view.plan[index]
            or type(timing.byte_count) is not int
            or not 1 <= timing.byte_count <= MAX_FRAME_BYTES
            or timing.byte_count != len(pattern_png(row.condition))
            or not all(
                type(value) is int and value >= 0
                for value in (timing.prepare_ns, timing.submit_ns, timing.wait_ns)
            )
        ):
            raise ValueError("Unmatched synthetic timing observation.")
        observed.append(
            {
                **row.public(),
                "png_bytes": timing.byte_count,
                "prepare_ns": timing.prepare_ns,
                "submit_ns": timing.submit_ns,
                "wait_ns": timing.wait_ns,
                "total_ns": timing.elapsed_ns,
            }
        )
    payload = {
        "schema": "synthetic-frame-timing-v1",
        "source": "synthetic",
        "inference_executed": False,
        "clock": "client_monotonic",
        "interval": "frame preparation through terminal reply, including polling",
        "planned": list(view.plan),
        "requests": observed,
    }
    return json.dumps(payload, indent=2, allow_nan=False).encode("utf-8")
