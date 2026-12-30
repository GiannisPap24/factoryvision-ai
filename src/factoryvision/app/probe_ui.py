"""Display only bounded, validated synthetic measurements in the Demo workspace."""

import os
from base64 import b64encode
from datetime import UTC, datetime
from functools import lru_cache

from factoryvision.app import language, probe_login
from factoryvision.app.localized import st
from factoryvision.inference import (
    probe_archive,
    probe_audit,
    probe_client,
    probe_report,
    probe_store,
)
from factoryvision.inference.capture_probe import CONDITIONS, pattern_png

_LABELS = {
    "reference": "Reference",
    "dim": "Dim light",
    "bright": "Bright light",
    "defocus": "Defocus",
    "horizontal_motion": "Horizontal motion",
}
_STATUS = {
    "reserved": "Reserved",
    "dispatched": "Measuring",
    "cancelling": "Stopping",
    "succeeded": "Measured",
    "cancelled": "Cancelled",
    "timed_out": "Timed out",
    "failed": "Failed",
    "interrupted": "Interrupted",
    "unknown": "Unconfirmed",
}
_ERRORS = {
    "access": "Diagnostics access denied. Sign in with an operator account.",
    "activity": "Account activity could not be verified. Preserve the account and request "
    "files for review. Do not retry.",
    "audit": "The independent activity log could not be verified. Checks are blocked. "
    "Keep the original log and reconnect its storage before refreshing.",
    "storage": "The local log could not be verified. Checks are blocked. Preserve the "
    "workspace and Windows profile records. See the recovery steps below.",
    "legacy": "This earlier log is read-only. It predates the Windows profile receipt. "
    "Keep the original records for review.",
    "busy": "Another session is using capture diagnostics. Refresh the log when it finishes. "
    "No new check was queued.",
    "reconciliation_required": "New checks are blocked. The local owner must verify the "
    "request log and confirm that the previous worker stopped. Do not retry.",
    "unconfirmed": "The last response could not be confirmed. Refresh the log to check "
    "the original request. No retry was sent.",
    "changed": "Another session changed the log. Refresh it before starting a new check.",
}
_JOB = "fv_diagnostics_job"
_VERIFICATION = "fv_diagnostics_verification"
_COMPARISON = "fv_diagnostics_comparison"


def opened():
    return _JOB in st.session_state


def close():
    probe_login.clear()
    for suffix in ("", "_actor", "_request", "_page"):
        st.session_state.pop(_ACTIVITY + suffix, None)
    _back()


def _back():
    st.session_state.pop("fv_probe_local_review", None)
    st.session_state.pop(_COMPARISON, None)
    st.session_state.pop(_VERIFICATION, None)
    job = st.session_state.pop(_JOB, None)
    if job is not None:
        job.cancel()


def _start(root, previous=None, plan=()):
    if probe_audit.REFERENCE_ENVIRONMENT in os.environ:
        return
    job = st.session_state.get(_JOB)
    if job is not None:
        visible = job.snapshot()
        if visible.busy or (previous is not None and visible is not previous):
            return
    if plan and _needs_review(st.session_state.get(_VERIFICATION), previous):
        return
    st.session_state.pop(_VERIFICATION, None)
    st.session_state[_JOB] = probe_client.CheckRun(
        root,
        previous,
        plan,
        audit_dir=os.environ.get(probe_audit.ENVIRONMENT),
        session=probe_login.session(),
    )


def _verify(root, previous):
    job = st.session_state.get(_JOB)
    visible = job.snapshot() if job is not None else None
    if visible is not previous or (visible and visible.busy):
        return
    st.session_state[_VERIFICATION] = probe_client.verify_history(
        root, previous=previous, session=probe_login.session()
    )


def _verify_button(root, view=None):
    if view is not None and probe_login.session() is not None:
        return
    st.button(
        "Verify history",
        icon=":material/fact_check:",
        disabled=not os.environ.get(probe_audit.ENVIRONMENT) or bool(view and view.busy),
        on_click=_verify,
        args=(root, view),
        help="Compare the independent log, workspace and Windows profile without changing them.",
    )


def _needs_review(check, view):
    if check is None or check.reason == "not_started":
        return False
    return check.status != "consistent" or not view.identity or check.slot_count != len(view.rows)


def _verification_result(check, view=None):
    if check is None:
        return
    if check.reason == "not_started":
        st.info(
            "**No history yet.** The independent log is prepared but has no linked workspace. "
            "If you expected records, stop and check the original storage."
        )
        return
    if check.status == "unverified":
        guidance = {
            "access": "Sign in with a supervisor account.",
            "activity": "Review not recorded. Preserve the account store and check access.",
            "busy": "Wait for the other session to finish, then check again.",
            "reference_unavailable": (
                "Check the separate copy and its storage. Use a complete copy with at least "
                "one event. Keep the original files."
            ),
            "reference_mismatch": (
                "The saved copy does not match the current history. "
                "Keep both versions for owner review. Do not retry."
            ),
            "sidecar_present": (
                "Keep the SQLite files together. Ask the owner to review them before "
                "opening or refreshing the log."
            ),
            "audit_unavailable": (
                "Check the original independent storage. Do not prepare a replacement log."
            ),
            "evidence_unavailable": (
                "Preserve the original workspace, Windows profile and independent log "
                "for owner review."
            ),
        }
        st.error(f"**History not verified.** {guidance[check.reason]}")
        return
    last = check.last_event
    details = (
        f"{check.slot_count} request{'s' if check.slot_count != 1 else ''} · "
        f"{check.event_count} event{'s' if check.event_count != 1 else ''}"
    )
    if last:
        state = last["intended_state"]
        label = {"dispatched": "Dispatch recorded", "cancelling": "Stop requested"}.get(
            state, _STATUS[state]
        )
        details += f" · Last request {last['slot']:02d} · {_LABELS[last['condition']]} · {label}"
    if check.status == "unresolved":
        dispatch = (
            "The worker may have started."
            if last["dispatch_possible"]
            else "No dispatch was recorded."
        )
        st.warning(
            f"**Unresolved request.** {dispatch} "
            "Ask the owner to confirm the worker stopped. Do not retry."
        )
    elif view and view.blocked:
        st.info(
            "**Records match.** Existing restrictions still apply. "
            "This check cannot resolve a missing reply or authorize a retry."
        )
    elif view and _needs_review(check, view):
        st.warning(
            "**Records match, but the display is out of date.** "
            "Select Refresh log before starting a new check."
        )
    elif check.reference_count is not None:
        if check.reference_count == check.event_count:
            st.success("**Exact match.** The saved copy covers the entire verified history.")
        else:
            st.info("**History extends the copy.** Only the earlier events are covered by it.")
    else:
        st.success(
            "**History consistent.** The independent log, workspace and Windows profile agree."
        )
    if check.reference_count is not None:
        later = check.event_count - check.reference_count
        st.caption(
            f"Covered by the copy · {check.reference_count} of {check.event_count} events"
            f" · {later} added later"
        )
    if view and not view.blocked and not _needs_review(check, view):
        details += f" · {view.remaining} of 64 slots left"
    st.caption(f"Last verification · {details}")


@lru_cache(maxsize=5)
def _swatch(condition):
    # The visible crop comes from the same deterministic pattern as the API worker.
    pixels = b64encode(pattern_png(condition)).decode("ascii")
    return f'<span class="fv-pattern"><img alt="" src="data:image/png;base64,{pixels}"></span>'


def _supervisor(root):
    if os.environ.get(probe_audit.ENVIRONMENT):
        st.caption("Review the independent log without opening or changing requests.")
        _verify_button(root)
        _verification_result(st.session_state.get(_VERIFICATION))
        return
    st.caption("Read-only local log · Independent logging is off.")
    if st.button("Review local log", icon=":material/history:"):
        st.session_state["fv_probe_local_review"] = probe_client.review_local(
            root, probe_login.session()
        )
    if "fv_probe_local_review" in st.session_state:
        rows = st.session_state["fv_probe_local_review"]
        if rows is None:
            st.error("Review unavailable. Keep the original files and check access.")
        elif not rows:
            st.info("No local requests found in this workspace.")
        else:
            last = rows[-1]
            state = _STATUS[last.state]
            if last.state in (*probe_store.ACTIVE, *probe_store.UNCERTAIN):
                st.warning("Unresolved request. Confirm worker termination. Do not retry.")
                state = "Unconfirmed"
            st.caption(
                f"Last review · Request {last.slot:02d} · {_LABELS[last.condition]} · {state}"
            )
            st.table(
                [
                    {
                        "Request": r.slot,
                        "Condition": _LABELS[r.condition],
                        "State": "Unconfirmed"
                        if r.state in probe_store.ACTIVE
                        else _STATUS[r.state],
                    }
                    for r in reversed(rows)
                ]
            )


_ACTIVITY = "fv_probe_activity"
_ACTIONS = {
    "reserved": "Run requested",
    "dispatched": "Dispatch authorized",
    "cancelling": "Cancel requested",
    "review": "Local log reviewed",
    "verify": "History verification",
    "compare": "Retained copy comparison",
    "inspect": "External log inspected",
}


def _event_text(entry):
    action = _ACTIONS.get(entry.action, _STATUS.get(entry.action))
    if entry.pattern:
        return f"Request {entry.slot:02d} · {_LABELS[entry.pattern]} · {action}"
    if entry.outcome == "unverified":
        return f"{action} · Unverified"
    if entry.action == "inspect":
        return f"{action} · {entry.events} events · File only"
    scope = (
        f"Requests 01–{entry.slot:02d}"
        if entry.slot > 1
        else ("Request 01" if entry.slot else "No requests")
    )
    if entry.action == "review":
        return f"{action} · {scope}"
    result = f"{action} · {entry.outcome.title()} · {scope}"
    if entry.action == "compare":
        return f"{result} · Copy covers {entry.covered} of {entry.events} events"
    return f"{result} · {entry.events} events"


def _activity(root):
    st.divider()
    if not st.toggle("Account activity", key=_ACTIVITY):
        st.caption("Supervisors can trace requests and reviews to signed-in accounts.")
        return
    history = probe_client.activity_history(root, probe_login.session())
    if history is None:
        st.error(
            "Activity unavailable. Wait for active checks to finish. If this persists, "
            "check archive access and preserve the original account and request files."
        )
        return
    if history.segments:
        archived = sum(e.number <= history.archived_through for e in history.entries)
        st.caption(
            f"{len(history.entries) - archived} live · {archived} archived · "
            f"{history.reviews_left} reviews left"
        )
        with st.expander(f"Verified archives · {len(history.segments)}"):
            for part in history.segments:
                stamp = datetime.fromtimestamp(part.stamp, UTC).strftime("%Y-%m-%d %H:%M:%S")
                st.caption(
                    language.message("Archive {} · {} · {} UTC", part.number, part.account, stamp)
                )
    if len(history.segments) == probe_archive.MAX_FILES:
        st.warning("Archive set full. Preserve all files and ask the owner to review capacity.")
    elif history.due:
        st.warning(
            f"Archive review due · {history.reviews_left} reviews left. "
            "Ask the administrator to preview an archive. Nothing is deleted automatically."
        )
    if history.earlier:
        if history.earlier == 1:
            st.info("Request 01 has no attribution. Its operator is unknown.")
        else:
            st.info(f"Requests 01–{history.earlier:02d} have no recorded operator.")
    if not history.entries:
        st.caption("No recorded account activity yet.")
        return
    st.caption("Newest first · Times in UTC. System entries show automatic outcomes.")
    accounts = sorted({e.account for e in history.entries if e.account})
    account = st.selectbox(
        "Filter by account",
        ["All accounts", *accounts],
        key=_ACTIVITY + "_actor",
        format_func=lambda value: (
            language.label(value) if value == "All accounts" else language.Literal(value)
        ),
    )
    selected = account != "All accounts"
    requests = {
        e.slot for e in history.entries if e.pattern and (not selected or e.account == account)
    }
    slot = (
        st.selectbox(
            "Filter by request",
            [0, *sorted(requests, reverse=True)],
            format_func=lambda n: f"Request {n:02d}" if n else "All requests and reviews",
            key=_ACTIVITY + "_request",
        )
        if requests
        else 0
    )
    visible = [
        e
        for e in reversed(history.entries)
        if (not selected or e.account == account or (e.role == "system" and e.slot in requests))
        and (not slot or (e.slot == slot if e.pattern else e.slot >= slot))
    ]
    if selected and requests:
        st.caption("Includes system outcomes for this account’s requests.")
    if slot and not selected:
        st.caption("Includes reviews that covered this request.")
    pages = (len(visible) + 4) // 5
    page = (
        st.selectbox(
            "Activity page",
            range(1, pages + 1),
            format_func=lambda n: f"{n} of {pages}",
            key=_ACTIVITY + "_page",
        )
        if pages > 1
        else 1
    )
    for entry in visible[5 * (page - 1) : 5 * page]:
        name = (
            f"{entry.account} · {language.label(entry.role.title())}"
            if entry.account
            else language.label("System")
        )
        stamp = datetime.fromtimestamp(entry.utc_seconds, UTC).strftime("%Y-%m-%d %H:%M:%S")
        st.markdown(f"**{_event_text(entry)}**")
        segment = next((s.number for s in history.segments if entry.number <= s.through), None)
        origin = f" · Archive {segment}" if segment else ""
        st.caption(language.Literal(f"{name} · {stamp} UTC{language.label(origin)}"))


def entry(root):
    with st.container(border=True, key="fv-card-diagnostics", gap="small"):
        st.subheader("Capture diagnostics")
        role = probe_login.gate(root, close)
        if not role:
            return
        if role in ("operator", "supervisor"):
            st.caption("Supervisors can see your account ID on diagnostic requests and reviews.")
        if probe_audit.REFERENCE_ENVIRONMENT in os.environ:
            if role == "operator":
                st.info("Review mode requires a supervisor. Sign out to switch accounts.")
                return
            st.caption(
                "Read-only review · Compare the verified history with the owner's saved copy. "
                "Opening the request log and running checks are disabled in this mode."
            )
            if st.button("Compare history", icon=":material/compare_arrows:"):
                st.session_state[_COMPARISON] = probe_client.verify_history(
                    root, compare=True, session=probe_login.session()
                )
            _verification_result(st.session_state.get(_COMPARISON))
            if role == "supervisor":
                _activity(root)
            return
        if role == "supervisor":
            _supervisor(root)
            _activity(root)
            return
        if role == "owner":
            st.caption("Single-user mode · Diagnostics sign-in is off.")
            with st.expander("Set up shared access"):
                st.write(
                    "Stop the app. In the original workspace, the workstation owner can "
                    "create the first administrator from a private terminal."
                )
                st.code("python -m factoryvision.probe_accounts init", language="shell")
                st.caption(
                    "Set FACTORYVISION_PROBE_REQUIRE_LOGIN=1 before restarting. "
                    "Sign in here to add operators and supervisors."
                )
        st.caption(
            "Compare brightness and edge contrast across five synthetic conditions."
            " No camera or model needed."
        )
        st.html(
            '<div class="fv-patterns" aria-hidden="true">'
            + "".join(_swatch(key) for key in CONDITIONS)
            + "</div>"
        )
        check = st.session_state.get(_VERIFICATION)
        with st.container(horizontal=True, gap="small"):
            st.button(
                "Capture diagnostics",
                icon=":material/tune:",
                on_click=_start,
                args=(root,),
                disabled=bool(
                    check and check.status == "unverified" and check.reason != "not_started"
                ),
            )
            if role == "owner":
                _verify_button(root)
        if role == "operator":
            st.caption(
                "Opening diagnostics may mark unfinished requests as interrupted. "
                "Ask a supervisor to review any disruption first."
            )
        elif os.environ.get(probe_audit.ENVIRONMENT):
            st.caption(
                "Verify first. Opening diagnostics can mark unfinished requests as interrupted."
            )
        else:
            st.caption(
                "Verification requires independent logging from the first check. "
                "Local checks remain available."
            )
        _verification_result(check)


def _metric(label, value, scale):
    if value is None:
        text = "—"
        length = 0
    else:
        text = f"{value:.2f}"
        length = min(100, 100 * value / scale)
    return (
        f'<div class="fv-check-value"><dt>{label}</dt><dd>{text}</dd>'
        f'<span aria-hidden="true"><i style="width:{length:.2f}%"></i></span></div>'
    )


def _readings(view, *, show_timing):
    latest = {row.condition: row for row in view.rows}
    timings = {t.slot: t.elapsed_ns / 1e6 for t in view.deliveries} if show_timing else {}
    pending = set(view.plan) - {row.condition for row in view.current}
    rows = []
    unresolved = view.review if not view.recovered else None
    for condition in CONDITIONS:
        row = latest.get(condition)
        if unresolved and condition == unresolved.condition:
            # Even a same-pattern row at the expected slot may belong to a different owner.
            row = None
            state = "Unconfirmed"
        elif condition in pending:
            row = None
            state = "Waiting" if view.busy else "Not submitted"
            if condition == view.attempting and not view.busy:
                state = {"busy": "Busy", "reconciliation_required": "Blocked"}.get(
                    view.problem, "Unconfirmed"
                )
        else:
            state = _STATUS[row.state] if row else ("Blocked" if view.blocked else "Ready")
            if row and row.state in probe_store.ACTIVE and not view.busy:
                state = "Unconfirmed"
        number = f"Request {row.slot:02d}" if row else "Preview"
        if unresolved and condition == unresolved.condition:
            number = f"Request {unresolved.slot:02d}"
        if row and row.slot in timings:
            number += f" · {timings[row.slot]:,.0f} ms"
        marker = "measured" if row and row.state == "succeeded" else "pending"
        if row and row.state in probe_store.ACTIVE:
            marker = "active"
        rows.append(
            f'<li>{_swatch(condition)}<div class="fv-check-name">'
            f"<strong>{_LABELS[condition]}</strong><span>{number}</span></div>"
            "<dl>"
            + _metric("Mean luma", row.luma if row else None, 255)
            + _metric("Edge RMS", row.contrast if row else None, 50)
            + f'</dl><span class="fv-check-state {marker}">{state}</span></li>'
        )
    st.html(
        '<ul class="fv-checks" aria-label="Latest synthetic readings by condition">'
        + "".join(rows)
        + "</ul>"
    )


def _feedback(view, stopping):
    if view.busy:
        if not view.plan:
            st.info("Opening the local request log…")
            return
        done = sum(row.state in probe_store.TERMINAL for row in view.current)
        label = "Stopping checks" if stopping else "Checking synthetic frames"
        st.progress(done / len(view.plan), text=f"{label} · {done} of {len(view.plan)} finished")
    elif view.problem in _ERRORS:
        st.error(_ERRORS[view.problem])
    elif view.review and not view.recovered:
        st.error(
            "This session cannot verify which entry belongs to the original request. "
            "New checks are blocked. Do not retry."
        )
    elif view.blocked:
        st.error(
            "An earlier request has an uncertain outcome. New checks are blocked. "
            "Preserve the original log for review. Do not retry the request."
        )
    elif view.recovered:
        row = view.recovered
        result = _STATUS[row.state]
        if row.state == "succeeded":
            result += f" · Mean luma {row.luma:.2f} · Edge RMS {row.contrast:.2f}"
        st.info(
            f"Log verified · Request {row.slot:02d} · {_LABELS[row.condition]} · "
            f"{result}. No retry was sent. "
            "Any new run starts a separate sequence."
        )
    elif view.problem == "stopped":
        st.warning("Sequence stopped. Remaining checks were not submitted.")
    elif view.current:
        last = view.current[-1]
        if last.state == "succeeded":
            n = len(view.current)
            label = "All five conditions" if n == 5 else _LABELS[last.condition]
            st.success(f"{label} · {n} of {len(view.plan)} measured. Local API closed.")
        else:
            st.warning(
                f"{_LABELS[last.condition]} · {_STATUS[last.state]}. "
                "Sequence stopped. No automatic retry."
            )


def _storage(view, reviewing):
    if reviewing:
        st.caption("Previously loaded readings · Verification does not refresh or retry requests.")
    elif view.problem == "legacy":
        st.caption(f"Earlier log · {len(view.rows)} records. New checks are disabled.")
    elif view.problem in _ERRORS:
        if view.rows:
            st.caption(
                f"Last known log · {len(view.rows)} confirmed requests. Refresh to check storage."
            )
        else:
            st.caption("Last known log · No confirmed records in this session.")
    elif not view.busy:
        detail = (
            "Workspace and Windows profile checks passed."
            if view.identity
            else "Run checks creates a local log and saves a 32-byte integrity receipt "
            "in your Windows profile. The receipt contains no images or readings."
        )
        st.caption(f"Local log · {len(view.rows)} of 64 slots used. {detail}")
        if view.audit_enabled:
            st.caption(
                "Independent activity log · Verified against this workspace. "
                "Each check records its slot, pattern and state transitions."
                if view.identity
                else "Independent activity log · Prepared. The first run binds it to this log."
            )
        else:
            st.caption("Independent activity log · Off. Only local continuity checks apply.")
    if (
        not view.busy
        and view.blocked
        and (
            view.review
            or view.problem in ("audit", "storage", "legacy", "reconciliation_required")
            or any(row.state in probe_store.UNCERTAIN for row in view.rows)
        )
    ):
        _recovery(view)


def _recovery(view):
    """Distinguish session evidence from the verified log and from a missing reply."""
    with st.expander("Storage and recovery", expanded=True):
        target = view.review
        if target and not view.recovered:
            st.markdown(f"**Original request {target.slot:02d} · {_LABELS[target.condition]}**")
            if view.problem:
                st.write(
                    "Check this request with Refresh log in the original workspace. "
                    "The sequence will not resume."
                )
            elif len(view.rows) < target.slot:
                st.write(
                    "The log has no entry for this slot. An empty slot cannot establish "
                    "whether the original request ran."
                )
            elif view.rows[target.slot - 1].condition != target.condition:
                st.write("The log shows a different condition at this slot.")
            else:
                st.write(
                    "A matching slot and pattern alone cannot confirm which session "
                    "reserved it. Do not use this reading as the original result."
                )
        if not view.problem or view.problem == "reconciliation_required":
            for row in view.rows:
                if row.state in probe_store.UNCERTAIN:
                    st.markdown(
                        f"**Request {row.slot:02d} · {_LABELS[row.condition]} · "
                        f"{_STATUS[row.state]}**"
                    )
                    st.write(
                        "The worker may have started. Completion is unconfirmed."
                        if row.charged
                        else "No dispatch was recorded. This slot remains reserved."
                    )
        if view.problem == "unconfirmed" and target:
            st.caption("Refresh log checks status only. It never submits another check.")
            return
        if view.audit_enabled or view.problem == "audit":
            st.write(
                "Preserve the independent activity log. The owner can inspect it separately. "
                "An intended transition alone cannot confirm execution."
            )
        st.write(
            "Keep the original log, workspace integrity file and Windows profile receipt. "
            "Do not replace, delete or reset files."
        )
        st.caption(
            "Ask the local owner to verify the records and confirm the worker stopped. "
            "Refresh log never submits another check."
        )


def _sequence_summary(view):
    """Keep earlier successes out of a partial or interrupted comparison."""
    reference = view.current[0]
    with st.expander("Compare this sequence"):
        st.caption("Changes from the reference in this sequence only. A dash means no comparison.")
        rows = []
        for i, condition in enumerate(view.plan):
            row = view.current[i] if i < len(view.current) else None
            measured = row and row.state == "succeeded"
            label = _LABELS[condition]
            if not measured:
                label += " · " + (_STATUS[row.state] if row else "Not submitted")
            rows.append(
                {
                    "Pattern": label,
                    "Δ Luma": f"{row.luma - reference.luma:+.2f}" if measured else "—",
                    "Δ Edge RMS": f"{row.contrast - reference.contrast:+.2f}" if measured else "—",
                    "Time (ms)": f"{view.deliveries[i].elapsed_ns / 1e6:,.2f}" if row else "—",
                }
            )
        with st.container(key="fv-table-probe-sequence"):
            st.table(rows)
        elapsed = sum(t.elapsed_ns for t in view.deliveries) / 1e6
        st.caption(
            f"{len(view.deliveries)} of {len(view.plan)} replies · {elapsed:,.2f} ms summed "
            "client time, including polling. Startup, shutdown and gaps between requests "
            "are excluded. The patterns cannot validate camera performance."
        )


def _frame_details(view, report):
    timings = {}
    if report:
        timings = {r.condition: (r, t) for r, t in zip(view.current, view.deliveries, strict=True)}
        if view.plan == CONDITIONS:
            _sequence_summary(view)
    title = "Frame preview and timing" if timings else "Frame preview"
    with st.expander(title):
        with st.container(horizontal=True, gap="medium", key="fv-frame-details"):
            with st.container(width=256, gap="small"):
                condition = st.selectbox(
                    "Preview pattern",
                    CONDITIONS,
                    index=CONDITIONS.index(next(iter(timings), CONDITIONS[0])),
                    format_func=_LABELS.__getitem__,
                    key="fv_preview_pattern",
                )
                frame = pattern_png(condition)
                pixels = b64encode(frame).decode("ascii")
                st.html(
                    f'<img class="fv-frame-preview" alt="{_LABELS[condition]} checkerboard" '
                    f'src="data:image/png;base64,{pixels}">'
                )
            with st.container(gap="small"):
                st.markdown(f"**{_LABELS[condition]}** · 256 × 256 px · PNG · {len(frame):,} bytes")
                if condition not in timings:
                    st.caption(
                        "Preview only. Select a test sequence and run it to measure the transfer. "
                        "Changing the preview never starts a request."
                    )
                else:
                    row, t = timings[condition]
                    stages = (
                        ("Prepare PNG", t.prepare_ns),
                        ("Submit to local API", t.submit_ns),
                        ("Wait for final status", t.wait_ns),
                    )
                    st.caption(
                        f"Request {row.slot:02d} · {_STATUS[row.state]} · Timed on this client"
                    )
                    bars = "".join(
                        f"<div><dt>{label}</dt><dd>{ns / 1e6:,.2f} ms</dd>"
                        '<span aria-hidden="true">'
                        f'<i style="width:{100 * ns / max(1, t.elapsed_ns):.2f}%">'
                        "</i></span></div>"
                        for label, ns in stages
                    )
                    st.html(
                        f'<dl class="fv-timing">{bars}<div><dt>Total observed</dt>'
                        f"<dd>{t.elapsed_ns / 1e6:,.2f} ms</dd></div></dl>"
                    )
                st.caption(
                    "Only the five built-in frames are accepted. Each PNG must match its "
                    "pattern byte for byte before the worker decodes it."
                )
        if timings:
            st.caption(
                "Timings include polling. They cover this sequence only and clear on refresh "
                "or exit. The JSON contains scalar diagnostics and timings only."
            )
            st.download_button(
                "Download timing JSON",
                report,
                file_name="synthetic-frame-timing.json",
                mime="application/json",
                on_click="ignore",
                icon=":material/download:",
            )


def _panel(root, polling):
    probe_login.check_panel(root, close)
    if not opened():
        st.rerun()
    job = st.session_state[_JOB]
    view = job.snapshot()
    check = st.session_state.get(_VERIFICATION)
    reviewing = _needs_review(check, view)
    if view.busy != polling:
        # Start or remove the fragment timer once. Rendering never submits work.
        st.rerun()
    with st.container(
        horizontal=True, gap="small", vertical_alignment="bottom", key="fv-check-actions"
    ):
        selection = st.selectbox(
            "Test sequence",
            ["all", *CONDITIONS],
            format_func=lambda key: _LABELS.get(key, "All five conditions"),
            disabled=view.busy,
            width=240,
            key="fv_probe_selection",
        )
        plan = CONDITIONS if selection == "all" else (selection,)
        if view.busy:
            st.button(
                "Cancel checks",
                icon=":material/stop_circle:",
                on_click=job.cancel,
                disabled=job.cancelling or not view.plan,
            )
        else:
            st.button(
                "Run checks",
                icon=":material/play_arrow:",
                type="primary",
                disabled=view.blocked or reviewing or len(plan) > view.remaining,
                on_click=_start,
                args=(root, view, plan),
            )
        _verify_button(root, view)
        st.button(
            "Refresh log",
            icon=":material/refresh:",
            disabled=view.busy,
            help="Reload readings. Unfinished requests may be marked as interrupted.",
            on_click=_start,
            args=(root, view),
        )
        st.button("Back to demo", icon=":material/arrow_back:", disabled=view.busy, on_click=_back)
    _verification_result(check, view)
    if (
        check
        and check.status == "consistent"
        and view.problem in ("audit", "storage", "busy", "changed")
    ):
        st.caption("The panel is still blocked. Select Refresh log to check access again.")
    elif not check or view.blocked or (view.recovered and not reviewing):
        _feedback(view, job.cancelling)
    if not reviewing and not view.busy and not view.blocked and len(plan) > view.remaining:
        st.warning(
            "Choose a single condition to use the remaining slots."
            if view.remaining
            else "All 64 request slots are used. This log is now read-only."
        )
    if not check or reviewing or view.blocked or check.reason == "not_started":
        _storage(view, reviewing)
    report = None
    if not reviewing and not view.busy and not view.blocked and (view.current or view.deliveries):
        try:
            report = probe_report.timing_json(view)
        except ValueError:
            st.warning(
                "The timing records do not match this sequence. "
                "Comparison and timing download are unavailable."
            )
    _readings(view, show_timing=report is not None)
    st.caption(
        "Latest reading per condition · Mean luma measures brightness (0–255). "
        "Edge RMS measures local contrast (0–50 display scale)."
    )
    if not reviewing and not view.busy and view.problem not in _ERRORS:
        _frame_details(view, report)
    if view.rows:
        with st.expander(f"Request log · {len(view.rows)}"):
            st.caption(
                "Dispatch possible means the worker may have started. "
                "A cancelled request still uses its slot."
            )
            with st.container(key="fv-table-probe-log"):
                st.table(
                    [
                        {
                            "Request": r.slot,
                            "Condition": _LABELS[r.condition],
                            "State": "Unconfirmed"
                            if r.state in probe_store.ACTIVE and not view.busy
                            else _STATUS[r.state],
                            "Dispatch possible": "Yes" if r.charged else "No",
                            "Mean luma": "—" if r.luma is None else f"{r.luma:.2f}",
                            "Edge RMS": "—" if r.contrast is None else f"{r.contrast:.2f}",
                        }
                        for r in reversed(view.rows)
                    ]
                )
    with st.expander("How to read these checks", type="compact"):
        st.write(
            "The same 256 × 256 checkerboard changes in brightness or blur. "
            "Dim and bright versions shift the mean. Blur softens edges and lowers "
            "contrast. Each preview is a cropped detail of its pattern."
        )
        st.caption(
            "One check runs at a time. Each reservation has five seconds to produce a "
            "measurement. Cleanup can take longer. Busy checks use no slot. Cancelled "
            "and timed-out reservations count towards the 64 slots."
        )
        st.caption(
            "Verify history compares saved records without changing them. Independent logging "
            "must be enabled from the first check. Refresh log can mark unfinished requests "
            "as interrupted. A match never authorizes a retry."
        )
        st.caption(
            "Each check saves its condition, status and any readings. "
            "Leaving this workspace stops pending checks."
        )
        st.caption(
            "Synthetic software check only. No camera, model, inspection history or "
            "research report is involved. Closing the browser alone may leave the "
            "selected sequence running. Use Cancel checks to stop it."
        )


def render(root):
    probe_login.check_panel(root, close)
    probe_login.gate(root, close)
    polling = st.session_state[_JOB].snapshot().busy
    st.fragment(run_every=0.25 if polling else None, key="fv-check-panel")(_panel)(root, polling)
