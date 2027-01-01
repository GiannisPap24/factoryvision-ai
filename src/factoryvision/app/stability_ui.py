"""Read-only stability plans, synthetic examples and bounded local report review."""

from hashlib import sha256
from html import escape

from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import stability as report

PREFIX = "fv_stability_"
OPEN = PREFIX + "open"
SAMPLE, PLAN, IMPORT = "Explore examples", "Review a test plan", "Read a local report"
HEALTHY, SLOW, GROWTH, STOPPED = CASES = (
    "Within example limits",
    "Rising latency",
    "Growing host memory",
    "Cancellation not confirmed",
)
SHORT, LONG = "6 cycles · 1 minute", "60 cycles · 30 minutes"
_STOPS = {
    "schedule": "A scheduled start was missed.",
    "budget": "A cycle exceeded a limit.",
    "request": "The request or duplicate response could not be verified.",
    "timeout": "The request timed out.",
    "worker": "The diagnostic worker did not succeed.",
    "cancel": "Cancellation could not be confirmed.",
    "reopen": "Read-only recovery could not be verified.",
    "cleanup": (
        "Worker or workspace cleanup could not be confirmed. "
        "Check the station before running again."
    ),
    "interrupted": "The test was interrupted.",
    "station": "The station check failed.",
}
_FLAGS = {
    "host": "Host memory growth exceeded the limit.",
    "slot": "The cycle exceeded its time slot.",
    "p95": "Request p95 exceeded the limit.",
    "cancel": "Cancellation exceeded the time limit.",
    "reopen": "Read-only recovery exceeded the time limit.",
}


def clear():
    for key in list(st.session_state):
        if key.startswith(PREFIX):
            st.session_state.pop(key)


def _example(case):
    spec = report.plan(report.CHECK)
    rows = ()
    for number in range(1, 7):
        cancel = number == 3
        if cancel and case == STOPPED:
            return spec, rows, report.summarize(spec, rows, "cancel")
        latency = 90 if cancel else (number * 1100 if case == SLOW else 220 + number * 8)
        row = report.Cycle(
            number,
            (number - 1) * 10000,
            latency + 1200,
            "cancelled" if cancel else "succeeded",
            latency,
            60 if cancel else None,
            120,
            None if cancel else 95,
            None if cancel else 46 * report.MIB,
            (72 + number * (9 if case == GROWTH else 1)) * report.MIB,
        )
        rows += (row,)
        if report.violations(rows, spec):
            return spec, rows, report.summarize(spec, rows, "budget")
    return spec, rows, report.summarize(spec, rows)


def _limits(spec):
    st.write(SHORT if spec["profile"] == report.CHECK else LONG)
    limits = spec["limits"]
    st.caption(
        language.message(
            "One request every {} s · Cancellation slots {} · Zero failures allowed",
            spec["slot_ms"] // 1000,
            ", ".join(map(str, spec["cancel_slots"])),
        )
    )
    st.caption(
        language.message(
            "Request p95 up to {} ms · cancel and reopen up to {} ms each · host growth "
            "up to {} MiB",
            limits["p95_request_ms"],
            limits["cancel_ms"],
            limits["host_growth_bytes"] // report.MIB,
        )
    )
    st.caption("One worker · 256 MiB job limit · 2 s user CPU · 5 s execution window")
    st.caption("Start delay up to 1 s · terminal reply within 12 s including polling")
    st.caption("Plan SHA-256")
    st.text(spec["plan_sha256"])


def _reading(value, unit="ms"):
    if value is None:
        return language.label("Unavailable")
    formatted = f"{value / report.MIB:.2f}" if unit == "MiB" else f"{value:g}"
    if language.greek():
        formatted = formatted.replace(".", ",")
    return formatted + " " + unit


def _chart(rows):
    # A text-based cycle selector below exposes every reading and the cancellation outcome.
    scale = ((max(r.request_ms for r in rows) + 99) // 100) * 100
    bars = []
    for row in rows:
        kind = "cancel" if row.state == "cancelled" else "request"
        bars.append(f'<i class="{kind}" style="height:{row.request_ms * 100 / scale:.3f}%"></i>')
    label = escape(language.label("Request times in cycle order"))
    st.html(
        language.Literal(
            f'<div class="fv-cycle-plot" role="img" aria-label="{label}">{"".join(bars)}</div>'
        )
    )
    st.caption(
        language.message(
            "Scale 0–{} ms · striped bars mark cancellation requests. Select a cycle for "
            "exact values.",
            scale,
        )
    )


def _readings(spec, rows, summary):
    if summary["outcome"] == "within_budget":
        st.success("All scheduled checks met these synthetic limits.")
    elif summary["stop"]:
        st.error(
            language.message(
                "Stopped at cycle {} · {}",
                len(rows) if summary["stop"] == "budget" else len(rows) + 1,
                language.label(_STOPS[summary["stop"]]),
            )
        )
    for flag in summary["flags"]:
        st.warning(_FLAGS[flag])
    st.write(
        language.message(
            "Verified cycles {} of {} · Measurements {} · Cancellations {} · Read-only reopens {}",
            len(rows),
            spec["cycles"],
            summary["measurements"],
            summary["cancellations"],
            summary["reopened"],
        )
    )
    stats = summary["request_ms"]
    if not stats:
        return
    st.caption(
        "Only verified measurements enter the latency distribution. Cancelled requests "
        "are separate."
    )
    st.write(
        language.message(
            "Median {} · p95 {} · maximum {}", *(_reading(stats[k]) for k in ("p50", "p95", "max"))
        )
    )
    st.write(
        language.message(
            "Median change from first to last half · {}", _reading(summary["median_shift_ms"])
        )
    )
    _chart(rows)
    st.write(
        language.message(
            "Longest cancellation {} · longest reopen {}",
            _reading(summary["max_cancel_ms"]),
            _reading(summary["max_reopen_ms"]),
        )
    )
    st.write(
        language.message(
            "Peak worker commit {} · maximum user CPU {}",
            _reading(summary["peak_job_bytes"], "MiB"),
            _reading(summary["max_cpu_ms"]),
        )
    )
    st.write(
        language.message(
            "Highest sampled host RAM {} · last minus first {}",
            _reading(summary["max_host_bytes"], "MiB"),
            _reading(summary["host_change_bytes"], "MiB"),
        )
    )
    st.caption(
        "Host RAM is sampled after each cycle. Worker commit is a separate Windows job "
        "reading. A rise alone cannot establish a leak."
    )
    n = st.selectbox(
        "Inspect cycle",
        range(1, len(rows) + 1),
        key=PREFIX + "cycle_" + sha256(repr(rows).encode()).hexdigest(),
    )
    row = rows[n - 1]
    st.write("Cancelled" if row.state == "cancelled" else "Measured")
    st.caption(
        language.message(
            "Start {} · full cycle {} · request {} · cancel {} · reopen {}",
            *(
                _reading(v)
                for v in (row.start_ms, row.total_ms, row.request_ms, row.cancel_ms, row.reopen_ms)
            ),
        )
    )
    st.caption(
        language.message(
            "Host RAM {} · worker commit {} · user CPU {}",
            _reading(row.host_bytes, "MiB"),
            _reading(row.job_bytes, "MiB"),
            _reading(row.cpu_ms),
        )
    )
    with st.expander("Limits for these cycles"):
        _limits(spec)


def _load(root):
    st.caption(
        "Select only the local synthetic stability JSON, up to 48 KiB. Checks verify "
        "consistency and the test program fingerprint. They cannot authenticate the file."
    )
    upload = st.file_uploader(
        "Stability report", type="json", max_upload_size=1, key=PREFIX + "upload"
    )
    previous = st.session_state.pop(PREFIX + "checked", None)
    if upload is None:
        return
    if not 0 < upload.size <= report.MAX_BYTES:
        raise report.Invalid()
    raw = upload.getvalue()
    fingerprint = sha256(raw).digest()
    if st.button("Check stability report", key=PREFIX + "check"):
        access.require(root, "operations", "stability-report")
    elif previous != fingerprint:
        return
    result = report.review(raw)
    access.recheck(root)
    st.session_state[PREFIX + "checked"] = fingerprint
    st.caption("Supplied report · origin unverified")
    _readings(*result)


def render(root):
    if not st.toggle("Performance & Stability Testing", key=OPEN):
        st.session_state.pop(PREFIX + "checked", None)
        return
    with st.container(border=True, key="fv-stability", gap="small"):
        st.subheader("Synthetic stability checks")
        st.caption(
            "Generated frames only. This view cannot start a listener, operate a camera "
            "or run a model."
        )
        tasks = (SAMPLE, PLAN, IMPORT) if access.can("operations") else (SAMPLE, PLAN)
        task = st.radio("Stability task", tasks, horizontal=True, key=PREFIX + "task")
        if task != IMPORT:
            st.session_state.pop(PREFIX + "checked", None)
        try:
            if task == SAMPLE:
                st.info("Illustrative readings only. No station performance was measured.")
                case = st.selectbox("Example session", CASES, key=PREFIX + "example")
                _readings(*_example(case))
            elif task == PLAN:
                label = st.selectbox("Test window", (SHORT, LONG), key=PREFIX + "profile")
                _limits(report.plan(report.CHECK if label == SHORT else report.SESSION))
                st.info(
                    "Agree the workload, duration and limits before a local run. A plan "
                    "fingerprint identifies the settings only."
                )
            else:
                _load(root)
        except (report.Invalid, OSError):
            st.warning("Check the original report, build, limits and complete sequence of cycles.")
