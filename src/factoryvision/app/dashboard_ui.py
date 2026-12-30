"""Role-specific entry points inside the existing V3 workspaces."""

from datetime import UTC, datetime, timedelta
from html import escape
from shutil import disk_usage

from factoryvision.app import activity, history_ui, presentation
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import (
    inspection_history,
    manual_store,
    model_registry,
    operations,
    visual_store,
)


def _stamp(value):
    return value.strftime("%Y-%m-%d %H:%M:%S UTC")


def _strip(title, cells):
    sections = "".join(
        f"<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd><dd>{escape(note)}</dd></div>"
        for label, value, note in cells
    )
    st.html(f'<dl class="fv-station" aria-label="{escape(title)}">{sections}</dl>')


def _backup(root, role):
    if role == "owner":
        return "Unverified", "Owner workspace · no station record"
    check = access.backup_status(root)
    if not check:
        return "Unverified", "No matching copy recorded here"
    stamp, changed = check
    return (
        "Changes since check" if changed else "Last file match",
        _stamp(datetime.fromtimestamp(stamp, UTC)),
    )


def station(root, role, statuses=None):
    now = datetime.now(UTC)
    try:
        storage = f"{disk_usage(root).free / 2**30:,.1f} GiB free"
    except (OSError, ValueError):
        storage = "Unavailable"
    cells = [("Station storage", storage, "Workspace drive · free space only")]
    if statuses is not None:
        ready = sum(bool(s["available"]) for s in statuses)
        cells.append(
            (
                "Model files",
                f"{ready} of {len(statuses)} ready",
                "Selected category · artifact checks",
            )
        )
        reading = st.session_state.get("fv_camera_check")
        if reading:
            when, width, height, brightness, edge = reading
            value = f"{width} × {height}"
            contrast = f"{edge:.2f}" if edge is not None else "unavailable"
            note = f"{_stamp(when)} · Brightness {brightness:.2f} · Edge {contrast}"
        else:
            value = "No reading"
            note = "Save a session reading in Inspect"
        cells.append(("Last camera check", value, note))
    cells.append(("Inspection backup", *_backup(root, role)))
    if statuses is not None:
        st.subheader("Station checks")
    _strip("Station checks", cells)
    if st.session_state.get("fv_camera_check") and statuses is not None:
        st.button(
            "Forget camera reading", on_click=st.session_state.pop, args=("fv_camera_check", None)
        )
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.button("Refresh status", icon=":material/refresh:")
        st.caption(
            "Checked " + _stamp(now) + " · Local station · No live camera check or restore test."
        )


def _jump(job):
    # This callback only requests navigation. Revalidate under the next bound grant.
    if not presentation.navigation_locked():
        st.session_state["fv_dashboard_job"] = job
        presentation.navigate("Reports")


def destination(root):
    job = st.session_state.pop("fv_dashboard_job", None)
    if job is None:
        return
    if not access.can("operations") or not isinstance(job, operations.Job):
        st.warning("This work item is unavailable.")
        return
    try:
        if job.source == "manual" and job in operations.reviews(root).jobs:
            st.session_state.update(
                fv_reports_focus="manual",
                manual_open=True,
                manual_jump=job.key,
                fv_dashboard_manual=job.version,
            )
            return
        if job.source == "visual" and job in operations.assignments(root).jobs:
            st.session_state.update(
                fv_reports_focus="visual",
                fv_visual_open=True,
                fv_library_filters=False,
                fv_work_queue="All cases",
                fv_follow_selection=job.key,
                fv_dashboard_visual=job.version,
            )
            return
    except (visual_store.StorageError, manual_store.ManualError):
        pass
    st.warning("This work item changed or is unavailable. Refresh the dashboard and select again.")


def _choose(jobs, label, action):
    if not jobs:
        return
    selected = st.selectbox(label, jobs, format_func=lambda j: f"{j.key[:12]} · {j.label}")
    st.caption(selected.label)
    st.button(
        action,
        icon=":material/arrow_forward:",
        on_click=_jump,
        args=(selected,),
        disabled=presentation.navigation_locked(),
        type="primary",
    )


def _assignments(root):
    st.subheader("Team assignments")
    try:
        queue = operations.assignments(root)
    except visual_store.StorageError:
        st.warning("Assignments unavailable. Check visual memory in Reports.")
        return
    _strip(
        "Visual follow-up",
        [
            ("Pending", str(queue.pending), "Assigned"),
            ("Overdue", str(queue.overdue), "Within pending"),
            ("Triage", str(queue.triage), "Unassigned"),
            ("Reopenings", str(queue.reopened), "Events"),
        ],
    )
    if not queue.jobs:
        st.caption("No open visual work in retained cases.")
    _choose(queue.jobs, "Visual work item", "Open visual case")
    if queue.teams:
        with st.expander("Work by team"):
            st.table([{"Team": t, "Pending": n, "Overdue": late} for t, n, late in queue.teams])
    st.caption("Visual memory · All teams · Earliest due date first, then priority · UTC")


def _reviews(root):
    st.subheader("Second reviews")
    try:
        work = operations.reviews(root)
    except manual_store.ManualError:
        st.warning("Second reviews unavailable. Check manual cases in Reports.")
        return
    delay = work.median_seconds
    _strip(
        "Manual reviews",
        [
            ("Pending", str(work.pending), "With crop"),
            ("Eligible", str(len(work.jobs)), "For you"),
            ("Completed", str(work.completed), "Second reviews"),
        ],
    )
    if work.jobs:
        _choose(work.jobs, "Review request", "Open manual case")
    elif work.pending:
        st.caption("Another supervisor must review your own observations.")
    else:
        st.caption("No outstanding manual review requests.")
    duration = str(timedelta(seconds=round(delay))) if delay is not None else "Unavailable"
    st.caption(f"Median wait to second review · {duration} · {work.completed} completed")
    st.caption(f"Manual observations including reviews · {work.observations} · Oldest first")


def _trends(root):
    st.subheader("Saved activity")
    st.caption("Local model history · Both categories · Excludes manual cases and unsaved runs")
    if not st.toggle("Show saved trends", key="fv_operations_trends"):
        st.caption("Open to read the last two weeks. Saving settings stay unchanged.")
        return
    try:
        windows = operations.trends(root)
    except inspection_history.HistoryError:
        st.warning("Trends unavailable. Check local inspection history in Reports.")
        return
    if any(w.limited for w in windows):
        st.warning(
            f"Showing up to {operations.LIMIT} latest runs per period. "
            "At least one period is incomplete. Do not compare totals."
        )
    if not any(w.runs for w in windows):
        st.info("No saved runs in either period. Production volume is unknown.")
    else:

        def column(w):
            if not w.runs:
                return ["No records"] + ["—"] * 5
            return [
                str(w.runs),
                str(w.inputs),
                str(w.results),
                f"{w.flags} / {w.assessed}" if w.assessed else "—",
                f"{w.traced} / {w.inputs}",
                str(w.items) if w.traced else "—",
            ]

        st.table(
            [
                {"Measure": label, "Last 7 days": current, "Previous 7 days": prior}
                for label, current, prior in zip(
                    (
                        "Saved runs",
                        "Scored inputs",
                        "Model results",
                        "Flags / assessed results",
                        "Linked / scored inputs",
                        "Distinct linked items",
                    ),
                    *map(column, windows),
                    strict=True,
                )
            ]
        )
    st.caption(
        f"{_stamp(windows[1].start)} to {_stamp(windows[0].end)} · "
        f"Split at {_stamp(windows[0].start)} · End times excluded."
    )
    st.caption(
        "Compare counts one input across methods. Flags only cover results with a "
        "defined threshold. They do not confirm defects. Item counts use product, lot and "
        "serial within each period. A dash means no denominator or identity."
    )


def _supervisor(root):
    st.caption(f"Retained cases · All product groups · Read {_stamp(datetime.now(UTC))}")
    layout = st.container(horizontal=True, key="fv-overview-layout", gap="medium")
    with layout.container(border=True, key="fv-card-assignments", gap="small"):
        _assignments(root)
    with layout.container(border=True, key="fv-card-reviews", gap="small"):
        _reviews(root)
    with st.container(border=True, key="fv-card-trends", gap="small"):
        _trends(root)
    with st.container(horizontal=True):
        st.button(
            "Inspection history",
            icon=":material/history:",
            on_click=presentation.open_history,
            disabled=presentation.navigation_locked(),
        )
        st.button(
            "Find a product",
            icon=":material/search:",
            on_click=_product,
            disabled=presentation.navigation_locked(),
        )


def _product():
    if not presentation.navigation_locked():
        st.session_state["production_open"] = True
        presentation.navigate("Reports")


def _operator(category, statuses, root):
    ready = any(s["available"] for s in statuses)
    layout = st.container(horizontal=True, key="fv-overview-layout", gap="medium")
    with layout.container(border=True, key="fv-card-start", gap="small"):
        st.caption("NEXT INSPECTION   /   " + category.upper())
        st.subheader("Inspect a product")
        st.write("Check the frame, confirm permission and add the product label when needed.")
        if not ready:
            st.caption("No verified model available. Preview and manual inspection are available.")
        with st.container(horizontal=True, key="fv-overview-actions"):
            st.button(
                "Start inspection" if ready else "Open Inspect",
                type="primary",
                icon=":material/center_focus_strong:",
                disabled=presentation.navigation_locked(),
                on_click=presentation.navigate,
                args=("Image inspection",),
            )
            presentation.manual_shortcut()
        st.button(
            "Open Batch",
            icon=":material/grid_view:",
            on_click=presentation.navigate,
            disabled=presentation.navigation_locked(),
            args=("Batch inspection",),
        )
    with layout.container(border=True, key="fv-card-workflow", gap="small"):
        st.subheader("Previous inspections")
        history_ui.overview(root)
        st.button(
            "Find a product",
            icon=":material/search:",
            on_click=_product,
            disabled=presentation.navigation_locked(),
        )
        st.button(
            "Inspection history",
            icon=":material/history:",
            on_click=presentation.open_history,
            disabled=presentation.navigation_locked(),
        )
        st.caption("Leaving clears session notes. Only supervisors can export saved inspections.")


def _name(key):
    return key.replace("_", " ").title().replace("Metalparts", "MetalParts")


def _method(record):
    st.markdown("**" + _name(record.model_id) + "**")
    st.caption(f"{record.dataset} · {record.status}")
    if record.metrics:
        for metric in record.metrics:
            level, _, detail = metric.scope.partition(":")
            name = "AUROC" if metric.name == "auroc" else "average precision"
            st.markdown(f"**{level.title()} {name}** · {metric.value}")
            st.caption(detail.strip())
    else:
        st.info(record.missing_metrics_reason)
    with st.expander("Protocol and sources · " + _name(record.model_id)):
        st.text(record.partition_scope)
        st.text(record.evaluation_protocol)
        st.text("Evidence ID · " + record.evidence_id)
        st.text("Run ID · " + (record.run_id or "Unavailable"))
        for ref in record.sources:
            st.text(ref.resource)
            st.code(ref.sha256, language=None, wrap_lines=True)


def research(root, category):
    st.subheader("Compare recorded methods")
    st.caption(f"Packaged registry · Read {_stamp(datetime.now(UTC))} · Run times unavailable")
    try:
        rows = operations.evidence(root, "cashew" if category == "Cashew" else "metalparts")
    except model_registry.RegistryInvalid:
        st.error("Evidence unavailable. Check the installed registry resources.")
        return
    st.write("Check each protocol. Recorded results cannot establish production readiness.")
    a, b = st.columns(2)
    choices = {e.model_id: e for e in rows}

    left = a.selectbox("First method", list(choices), format_func=_name)
    right = b.selectbox("Second method", [k for k in choices if k != left], format_func=_name)
    with a, st.container(border=True):
        _method(choices[left])
    with b, st.container(border=True):
        _method(choices[right])
    st.caption("Cashew test observed · MetalParts exploratory · PCB1 blocked · PCB2 inconclusive")
    st.caption("No inference, training or access to saved inspections is needed.")


def dashboard(root, role, category, statuses):
    if role == "owner":
        view = st.radio(
            "Overview mode",
            ("Inspection", "Supervision", "Research evidence"),
            horizontal=True,
            key="fv_owner_dashboard",
            disabled=presentation.navigation_locked(),
        )
        if view == "Research evidence":
            research(root, category)
            return
    else:
        view = "Supervision" if role == "supervisor" else "Inspection"
    if view == "Supervision":
        _supervisor(root)
    elif role == "operator":
        _operator(category, statuses, root)
    else:
        presentation.overview(
            category, statuses, root, station_checks=lambda: station(root, role, statuses)
        )
        return
    station(root, role, statuses)
    if role == "operator":
        activity.render()
