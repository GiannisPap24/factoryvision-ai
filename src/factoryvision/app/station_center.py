"""Station Health Center. Explicit local checks inside Overview and administration."""

import json
import re
import sqlite3
from datetime import UTC, datetime
from html import escape
from shutil import disk_usage

from factoryvision import (
    handoff_restart,
    integration_drill,
    proposal_check,
    release_pair,
    runtime_notices,
    station_check,
    supervisor_drill,
    update_drill,
)
from factoryvision.app import handoff_practice, language, presentation, recovery_ui
from factoryvision.app.localized import st
from factoryvision.domain import incident_brief, station_health
from factoryvision.inference import inspection_access as access

_PREFIX = "fv_hc_"
_OPEN = _PREFIX + "open"
_TOOL = _PREFIX + "tool"
_RECOVERY_RESULTS = ("handoff", "restart", "supervisor")
_TOOL_RESULTS = ("custody", "pair", "drill", "verification", "demo", "notices", *_RECOVERY_RESULTS)
_TOOLS = {
    "owner": (
        "Status",
        "Operations",
        "Releases",
        "Recovery status",
        "Recovery tests",
        "Data custody",
    ),
    "administrator": ("Status", "Releases", "Recovery status", "Recovery tests"),
    "supervisor": ("Status", "Operations", "Data custody"),
}
_INSTALL = {
    "RECORD_MATCHES": ("Record matches", "Reference pending", "info"),
    "BASELINE_MATCHES": ("Build verified", "Reference matches", "success"),
    "BASELINE_MISMATCH": ("Build differs", "Stop handover", "error"),
    "PROFILE_MISMATCH": ("Profile mismatch", "Review dependencies", "error"),
    "RECORD_UNAVAILABLE_OR_INVALID": ("Unverified", "Check installed files", "warning"),
}
_HEALTH = {
    "HOLD": ("On hold", "Reconcile pending work", "error"),
    "INVESTIGATE": ("Investigate", "Limit exceeded", "warning"),
    "INCOMPLETE": ("Incomplete", "More observations needed", "warning"),
    "WITHIN_SUBMITTED_LIMITS": ("Within limits", "Submitted windows only", "success"),
}
_FAILURES = (OSError, ValueError, RuntimeError, sqlite3.Error, EOFError)


def clear():
    for key in list(st.session_state):
        if key.startswith(_PREFIX):
            del st.session_state[key]


def _switch():
    if st.session_state.get(_OPEN):
        previous = _get("overview")
        clear()
        if previous:
            st.session_state["fv_owner_dashboard"] = previous
    else:
        _reset()


def opened(role):
    return role in _TOOLS and st.session_state.get(_OPEN, False)


def toggle(role, *, disabled=False):
    if role in _TOOLS:
        back = opened(role)
        st.button(
            ("Back to administration" if role == "administrator" else "Back to dashboard")
            if back
            else "Station Health Center",
            key="fv_station_center_link",
            icon=":material/arrow_back:" if back else ":material/monitor_heart:",
            on_click=_switch,
            disabled=disabled,
        )


def _forget(*names):
    if "handoff" in names:
        handoff_practice.reset()
    for name in names:
        st.session_state.pop(_PREFIX + name, None)


def _authorize(root, role, tool):
    if tool not in _TOOLS.get(role, ()) or access.dashboard_role(root) != role:
        raise access.Denied()


def _get(name):
    return st.session_state.get(_PREFIX + name)


def _put(name, value):
    st.session_state[_PREFIX + name] = value


def _pin(label, key, *results):
    return st.text_input(
        label, key=_PREFIX + key, max_chars=64, autocomplete="off", on_change=_forget, args=results
    ).strip()


def _valid(value):
    return re.fullmatch("[0-9a-f]{64}", value) is not None


def _replace_upload(key, results):
    _forget(*results)
    if key == "manifest":
        st.session_state[_PREFIX + "consent"] = False
        _forget("checked_day")


def _upload(label, extension, key, *results):
    return st.file_uploader(
        label,
        type=extension,
        key=_PREFIX + key,
        max_upload_size=8 if extension == "whl" else 1,
        on_change=_replace_upload,
        args=(key, results),
    )


def _export(label, data, name, mime="application/json"):
    if not isinstance(data, bytes):
        data = json.dumps(data, sort_keys=True, indent=2).encode("utf-8")
    st.download_button(
        label,
        access.download(data),
        name,
        mime,
        on_click="ignore",
        icon=":material/download:",
        key=_PREFIX + name,
    )


def _panels(key):
    layout = st.container(horizontal=True, gap="medium", key="fv-health-" + key)
    return (
        layout.container(border=True, gap="small", key="fv-health-main-" + key),
        layout.container(border=True, gap="small", key="fv-health-side-" + key),
    )


def _cards(cells):
    def item(label, value, note, tone):
        return (
            f'<div class="fv-hc-{tone}"><dt>{escape(label)}</dt>'
            f"<dd>{escape(value)}</dd><dd>{escape(note)}</dd></div>"
        )

    st.html(
        '<dl class="fv-hc-grid" aria-label="Station summary">'
        + "".join(item(*cell) for cell in cells)
        + "</dl>"
    )


def _storage(root):
    try:
        usage = disk_usage(root)
        return ("Free space", f"{usage.free / 2**30:,.1f} GiB", "Workspace drive", "info")
    except (OSError, ValueError):
        return ("Free space", "Unavailable", "Check local storage", "warning")


def _backup(root, role):
    if role == "owner":
        return ("Inspection backup", "Unverified", "No station record", "neutral")
    record = access.backup_status(root)
    if not record:
        return ("Inspection backup", "Unverified", "No matching copy recorded here", "warning")
    stamp, changed = record
    return (
        "Inspection backup",
        "Changes since check" if changed else "Last file match",
        datetime.fromtimestamp(stamp, UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "warning" if changed else "info",
    )


def _summary(root, role, profile):
    cells = [
        ("Installation", *_INSTALL[profile["installation_status"]]),
        _storage(root),
        _backup(root, role),
    ]
    if "Operations" in _TOOLS[role]:
        record = _get("operations")
        cells.append(
            (
                "Operations",
                *(
                    _HEALTH[record["status"]]
                    if record
                    else ("No readings", "Load operating windows", "neutral")
                ),
            )
        )
    return cells


def _jump(tool):
    _forget(*_TOOL_RESULTS)
    st.session_state[_TOOL] = tool
    _put("focus", True)


def _next(label, tool):
    st.button(
        label,
        on_click=_jump,
        args=(tool,),
        icon=":material/arrow_forward:",
        key=_PREFIX + "jump_" + tool,
    )


def _status(role, profile, cells):
    main, side = _panels("status")
    with main:
        st.subheader("Installation check")
        st.caption("Compare the installed app with a reference ID kept separately.")
        result = profile["installation_status"]
        if result == "PROFILE_MISMATCH":
            st.error("Review the Windows runtime and package versions before handover.")
            if profile["package_version_mismatches"]:
                st.text(", ".join(profile["package_version_mismatches"]))
        elif result == "RECORD_UNAVAILABLE_OR_INVALID":
            st.warning(
                "No valid installed record. A source checkout needs a separate wheel "
                "installation for this check."
            )
        else:
            st.caption("Installed build ID")
            st.code(profile["baseline_id"], language=None, wrap_lines=True)
            st.caption(
                language.message(
                    "{} package and license files checked.", profile["verified_entries"]
                )
            )
        if result == "BASELINE_MATCHES":
            st.success("The installed build matches the reference.")
        elif result == "BASELINE_MISMATCH":
            st.error("The reference differs from this installation. Stop handover.")
        if _get("approved") and _PREFIX + "reference" not in st.session_state:
            _put("reference", _get("approved"))
        value = _pin("Approved build ID", "reference", "approved", "operations", "series")
        with st.container(horizontal=True, gap="small"):
            if st.button(
                "Verify installation",
                type="primary",
                disabled=not value,
                icon=":material/verified:",
            ):
                if _valid(value):
                    _put("approved", value)
                    st.rerun()
                else:
                    st.error("Enter 64 lowercase hexadecimal characters.")
            st.button("Refresh checks", icon=":material/refresh:")
        st.caption(
            "The station checks package versions only for dependencies. A file match "
            "cannot authorize deployment."
        )
    with side:
        st.subheader("Next actions")
        if result != "BASELINE_MATCHES":
            st.markdown("**Confirm the installation**")
            st.write(
                "Obtain the reference from the release owner. Keep handover on hold "
                "until it matches."
            )
        if cells[2][1] != "Last file match":
            st.markdown("**Review backup coverage**")
            st.write(
                "Ask the custodian for a current encrypted copy and an isolated restore check."
            )
        else:
            st.markdown("**Confirm recovery separately**")
            st.write(
                "A past file match cannot prove that the copy is still available or restorable."
            )
        if "Operations" in _TOOLS[role]:
            report = _get("operations")
            if report and report["status"] != "WITHIN_SUBMITTED_LIMITS":
                st.warning("Review the recorded operating issues before resuming.")
            _next("Review operations", "Operations")
        if "Releases" in _TOOLS[role]:
            _next("Compare releases", "Releases")
        if "Recovery status" in _TOOLS[role]:
            _next("Check recovery status", "Recovery status")
    with st.expander("Backup and recovery checklist"):
        st.write("1. Check the last file match and any later station changes.")
        st.write(
            "2. Have the administrator and supervisor verify the encrypted copy and "
            "independent receipt offline."
        )
        st.write(
            "3. Rehearse recovery in a new directory. Preserve newer records and "
            "verify access before handover."
        )
        st.caption("This view never creates or restores a backup. Diagnostic recovery is separate.")


_ISSUES = {
    "build_unconfirmed": "Build not confirmed",
    "interruption": "Interrupted work",
    "unresolved_requests": "Unknown outcomes",
    "insufficient_volume": "Insufficient volume",
    "failure_rate": "Excess failures",
    "slow_completions": "Late completions",
}


def _sample():
    return {
        "schema": "station-windows-v1",
        "build_id": "0" * 64,
        "window_minutes": 60,
        "limits": {
            "minimum_requests": 10,
            "max_failure_bps": 200,
            "late_after_ms": 1500,
            "max_late_bps": 500,
        },
        "windows": [
            dict(
                sequence=i,
                completed=100,
                failed=failures,
                late=late,
                interrupted=0,
                unknown=int(i == 4),
            )
            for i, (failures, late) in enumerate(
                ((0, 2), (1, 3), (4, 7), (5, 12), (1, 5), (0, 1)), 1
            )
        ],
    }


def _rate(value):
    return "—" if value is None else language.label(f"{value / 100:.2f}%")


def _plot(series):
    # The chart is supplementary. The table gives exact counts and breach status.
    limit = series["limits"]["max_late_bps"]
    windows = series["windows"]
    peak = max(
        (row["late"] * 10000 / row["completed"] for row in windows if row["completed"]), default=0
    )
    ceiling = min(100, max(5, 5 * int(max(peak, limit) // 500 + 1)))

    def over(row):
        return row["late"] * 10000 > row["completed"] * limit

    def bar(row):
        if not row["completed"]:
            return '<i class="fv-hc-missing"></i>'
        height = round(10000 * row["late"] / row["completed"] / ceiling, 3)
        kind = "late" if over(row) else "normal"
        return f'<i class="fv-hc-{kind}" style="height:{height}%"></i>'

    bars = "".join(bar(row) for row in windows)
    st.caption(
        language.message("Late completions · 0–{}% · Dashed limit {}", ceiling, _rate(limit))
    )
    st.html(
        f'<div class="fv-hc-chart" aria-hidden="true">{bars}'
        f'<b style="bottom:{limit / ceiling}%"></b></div>'
    )
    with st.expander("Window counts"):
        st.table(
            [
                {
                    "Window": x["sequence"],
                    "Completed": x["completed"],
                    "Late": x["late"],
                    "Late rate": "—"
                    if not x["completed"]
                    else "Limit exceeded"
                    if over(x)
                    else "Within limits",
                    "Failed": x["failed"],
                    "Interrupted": x["interrupted"],
                    "Unknown": x["unknown"],
                }
                for x in windows
            ]
        )


def _findings(report, sample):
    if sample:
        st.info("Synthetic incident · This example does not affect the station summary.")
    status = report["status"]
    title, _, tone = _HEALTH[status]
    getattr(st, tone)(title)
    limits = report["limits"]
    st.caption(
        language.message(
            "{} windows · {} minutes each · Late after {} ms",
            report["windows"],
            report["window_minutes"],
            limits["late_after_ms"],
        )
    )
    st.table(
        [
            {
                "Measure": label,
                "First": _rate(report["first"][key]),
                "Latest": _rate(report["latest"][key]),
                "Limit": _rate(limits["max_" + key]),
            }
            for label, key in [("Failure rate", "failure_bps"), ("Late rate", "late_bps")]
        ]
    )
    if report["first_occurrence"]:
        st.markdown("**First occurrence**")
        for reason, n in report["first_occurrence"].items():
            text = language.label(_ISSUES[reason])
            st.write(language.message("{} · Window {}", text, n) if n else text)
        st.caption("A later normal window does not resolve an earlier issue.")
    locale = "el" if language.greek() else "en"
    brief = incident_brief.render(report, locale)
    if sample:
        with st.expander("Example handover"):
            st.markdown(language.Literal(brief.replace("# FactoryVision AI · ", "### ")))
    else:
        _export(
            "Download incident checklist",
            brief.encode(),
            f"station-incident-{locale}.md",
            "text/markdown",
        )


def _operations(root, role, profile):
    left, right = _panels("operations")
    with left:
        st.subheader("Operating windows")
        st.caption(
            "Upload aggregate JSON for a single build. Include consecutive windows and "
            "predeclared limits."
        )
        upload = _upload(
            "Operating windows JSON", "json", "windows", "operations", "demo", "series"
        )
        st.caption("Up to 48 KiB · Local session only · No background monitoring")
        if not _get("approved"):
            st.caption("Enter the approved build ID under Status before checking a series.")
        if st.button("Check windows", type="primary", disabled=not (upload and _get("approved"))):
            _forget("operations", "demo", "series")
            _authorize(root, role, "Operations")
            access.require(root, "operations")
            try:
                result = station_health.check(upload.getvalue(), profile)
            except _FAILURES:
                st.error("Check the JSON format, counts, limits and window order.")
            else:
                _put("operations", result)
                series = json.loads(upload.getvalue().decode("utf-8"))
                _put("series", {"windows": series["windows"], "limits": series["limits"]})
                st.rerun()
        with st.container(horizontal=True):
            _export("Download template", station_health.template(), "station-windows.json")
            st.button(
                "Try sample incident", on_click=_put, args=("demo", True), disabled=bool(upload)
            )
        st.caption(
            "Rates use basis points. A limit of 100 means 1%. These checks do not "
            "measure model drift."
        )
    with right:
        st.subheader("Incident review")
        if _get("demo"):
            series = _sample()
            simulated = {
                "installation_status": "BASELINE_MATCHES",
                "baseline_id": series["build_id"],
            }
            _findings(station_health.check(json.dumps(series).encode(), simulated), True)
            _plot(series)
        elif report := _get("operations"):
            if not upload:
                st.caption("Last check this session. Choose a file to run a new check.")
            _findings(report, False)
            if data := _get("series"):
                _plot(data)
        else:
            st.write("The first affected window and a checklist for each role will appear here.")
            st.caption("The checklist excludes identifiers and workload counts.")


_CASES = {
    "operator_rollback": "Operator rollback",
    "interrupted_switch": "Interrupted switch",
    "unconfirmed_restart": "Unconfirmed restart",
    "damaged_candidate": "Damaged candidate",
    "changed_records": "New records",
    "lost_backup": "Missing backup",
    "damaged_previous": "Damaged previous build",
    "rolled_back": "Previous build restored",
    "prepared": "Previous build retained",
    "hold": "Hold for review",
    "duplicate": "Duplicate request",
    "link_loss": "Link loss",
    "timeout": "Timeout",
    "restart_unresolved": "Unresolved restart",
    "before_commit": "Before commit",
    "before_receipt": "Before receipt",
    "after_receipt": "After receipt",
    "manual_no_commit": "No committed request",
    "receipt_mismatch_hold": "Receipt mismatch · Hold",
    "manual_reconciliation": "Manual reconciliation",
    "before_request": "Before the request",
    "request_unsealed": "Request recorded before checkpoint",
    "request_pending": "Request awaiting reply",
    "reply_unsealed": "Reply recorded before checkpoint",
    "reply_recorded": "Reply and checkpoint saved",
    "manual_completed": "Reply on file · Manual control",
}


def _wheel(name, label):
    st.markdown(label)
    args = ("pair", "drill", "verification")
    upload = _upload(
        "Previous wheel" if name == "previous" else "Candidate wheel", "whl", name, *args
    )
    pin = _pin(
        "Previous SHA-256" if name == "previous" else "Candidate SHA-256", name + "_pin", *args
    )
    return upload, pin


def _pair(inputs):
    return tuple(release_pair.inspect(f.getvalue(), pin) for f, pin in inputs)


_NOTICES = {
    "match": "Files match",
    "no_notice": "No separate notice",
    "missing": "Package missing",
    "ambiguous": "Multiple entries",
    "version_mismatch": "Different package version",
    "files_changed": "Metadata or notices differ",
    "unavailable": "Check unavailable",
}


def _runtime(root, role):
    st.subheader("Runtime packages and notices")
    st.caption(
        "Compare the current Python environment with the Windows app profile. "
        "Only package metadata and accompanying notices are checked."
    )
    if st.button("Check runtime packages", icon=":material/inventory_2:"):
        _forget("notices")
        _authorize(root, role, "Releases")
        try:
            with st.spinner("Checking installed metadata…"):
                result = runtime_notices.report()
            _authorize(root, role, "Releases")
            _put("notices", result)
        except _FAILURES:
            st.error("Runtime check unavailable. Check the installation and local access.")
    if not (report := _get("notices")):
        return
    rows = report["components"]
    if report["status"] == "INVENTORY_MATCH":
        st.info("The inventory matches the Windows app profile.")
    else:
        st.warning(
            "Review the environment. Development tools can add packages. "
            "Repeat the check in an isolated app installation."
        )
    st.write(
        language.message(
            "{} expected packages · {} matching notices · {} discrepancies · {} extra packages",
            len(rows),
            report["matching_notices"],
            report["discrepancies"],
            report["additional_distributions"],
        )
    )

    def items(records):
        return [
            {
                "Package name": language.Literal(row["component"]),
                "Expected version": language.Literal(row["expected_version"]),
                "Outcome": _NOTICES[row["status"]],
            }
            for row in records
        ]

    follow_up = [row for row in rows if row["status"] != "match"]
    if follow_up:
        st.markdown("**Review separately**")
        st.table(items(follow_up))
    if report["without_notice"]:
        st.caption(
            "For a package without a separate notice, consult the source license "
            "and the distribution review before bundling it."
        )
    with st.expander("All expected packages"):
        st.table(items(rows))
    st.caption(
        "Last check this session. Recheck after changes. "
        "This does not verify dependency code or grant redistribution rights."
    )


def _releases(root, role):
    with st.container(border=True, key="fv-health-runtime"):
        _runtime(root, role)
    st.subheader("Compare release packages")
    st.caption(
        "Use two approved wheel files and separately held SHA-256 values. Up to 8 MiB "
        "each. Packages are never installed or run."
    )
    left, right = st.columns(2)
    with left:
        old = _wheel("previous", "**Previous build**")
    with right:
        new = _wheel("candidate", "**Candidate build**")
    inputs = (old, new)
    available = all(f and f.size <= 8 * 1024**2 and _valid(pin) for f, pin in inputs)
    if st.button("Compare packages", type="primary", disabled=not available):
        _forget("pair", "drill", "verification")
        _authorize(root, role, "Releases")
        try:
            _put("pair", release_pair.compare(*_pair(inputs)))
        except _FAILURES:
            st.error("Package comparison failed. Verify both copies and their SHA-256 values.")
    result = _get("pair")
    if not result or not available:
        return
    _cards(
        [
            (
                label,
                str(result[key]),
                "Package entries",
                "warning" if key == "protected_changes" and result[key] else "info",
            )
            for key, label in (
                ("added", "Added"),
                ("removed", "Removed"),
                ("changed", "Changed"),
                ("protected_changes", "Protected changes"),
            )
        ]
    )
    if result["status"] != "REVIEW_REQUIRED":
        st.warning(
            "These builds are identical."
            if result["status"] == "SAME_BUILD"
            else "Protected files changed. Stop and request independent review."
        )
        return
    st.caption("Review all differences independently before any installation.")
    with st.expander("Build identifiers"):
        for name, label in (("previous_id", "Previous build"), ("candidate_id", "Candidate build")):
            st.caption(label)
            st.code(result[name], language=None, wrap_lines=True)
    main, side = _panels("updates")
    with main:
        st.subheader("Update and rollback")
        st.write(
            "Rehearse seven cases in temporary slots with synthetic records. The "
            "active installation stays unchanged."
        )
        if st.button("Rehearse update", icon=":material/history:"):
            _forget("drill")
            _authorize(root, role, "Releases")
            try:
                drill = update_drill.report(*_pair(inputs))
                _authorize(root, role, "Releases")
                _put("drill", drill["scenarios"])
            except _FAILURES:
                st.error(
                    "Rehearsal unavailable. Check the package pair and private temporary folder."
                )
        if cases := _get("drill"):
            st.table(
                [
                    {"Scenario": _CASES[x["scenario"]], "Outcome": _CASES[x["outcome"]]}
                    for x in cases
                ]
            )
            st.caption("Holds are expected when records change or fallback evidence is missing.")
    with side:
        st.subheader("Installed version")
        target = st.radio(
            "Expected version",
            ("previous", "candidate"),
            format_func={"previous": "Previous build", "candidate": "Candidate build"}.get,
            key=_PREFIX + "target",
            on_change=_forget,
            args=("verification",),
        )
        if st.button("Check installed version"):
            _forget("verification")
            _authorize(root, role, "Releases")
            try:
                _put("verification", release_pair.verify(*_pair(inputs), target))
            except _FAILURES:
                st.error("Installation verification unavailable.")
        if verification := _get("verification"):
            outcome = verification["status"]
            if outcome == "BASELINE_MATCHES":
                st.success("The selected build is installed.")
            elif outcome == "BASELINE_MISMATCH":
                st.error("A different build is installed. Stop handover.")
            else:
                st.warning("No confirmed installed build. Check the installation under Status.")


def _supervisor(root, role):
    st.subheader("Supervisor interruption")
    st.write(
        "Stop a test supervisor at five points. A new process checks the journal "
        "against the last saved checkpoint without sending a request."
    )
    if st.button("Test supervisor restart", icon=":material/restart_alt:"):
        _forget("supervisor")
        _authorize(root, role, "Recovery tests")
        try:
            with st.spinner("Checking recovery after supervisor loss…"):
                result = supervisor_drill.report()
            _authorize(root, role, "Recovery tests")
            _put("supervisor", result["scenarios"])
        except _FAILURES:
            st.error(
                "Supervisor test unavailable. Check the local interpreter and temporary storage."
            )
    if cases := _get("supervisor"):
        st.table(
            [
                {"Stopped": _CASES[row["stopped"]], "Outcome": _CASES[row["outcome"]]}
                for row in cases
            ]
        )
        st.info("Three manual starts and two holds. No request was replayed.")
        st.caption(
            "A hold is expected if the journal changed before the checkpoint was saved. "
            "These test records are temporary."
        )


def _recovery(root, role):
    left, right = _panels("recovery")
    with left:
        st.subheader("Request handling")
        st.write(
            "Simulate duplicate requests, a lost connection, a timeout and an unresolved restart."
        )
        if st.button("Run handoff simulation", type="primary"):
            _forget("handoff")
            _authorize(root, role, "Recovery tests")
            try:
                scenarios = integration_drill.report()["scenarios"]
                _authorize(root, role, "Recovery tests")
                _put("handoff", scenarios)
            except _FAILURES:
                st.error("Simulation unavailable. Check local temporary storage.")
    with right:
        st.subheader("Sender interruption")
        st.write("Stop a test process at three points while its supervisor stays active.")
        if st.button("Test process interruption", icon=":material/power_settings_new:"):
            _forget("restart")
            _authorize(root, role, "Recovery tests")
            try:
                with st.spinner("Checking manual recovery…"):
                    cases = handoff_restart.report()["scenarios"]
                _authorize(root, role, "Recovery tests")
                _put("restart", cases)
            except _FAILURES:
                st.error(
                    "Interruption test unavailable. Check the local interpreter and "
                    "temporary storage."
                )
        if cases := _get("restart"):
            st.table(
                [{"Stopped": _CASES[x["stopped"]], "Outcome": _CASES[x["outcome"]]} for x in cases]
            )
            st.caption("No request was replayed. A missing receipt requires manual review.")
    if scenarios := _get("handoff"):
        with st.container(border=True):
            handoff_practice.render(
                scenarios, _CASES, lambda: _authorize(root, role, "Recovery tests")
            )
        with handoff_practice.results():
            st.table(
                [
                    {
                        "Scenario": _CASES[x["scenario"]],
                        "Requests": len(x["issued"]),
                        "Pending": x["final"]["outstanding"],
                    }
                    for x in scenarios
                ]
            )
            st.caption("The unresolved request stays under manual control.")
    with st.container(border=True):
        _supervisor(root, role)
    st.caption("Synthetic requests only. No equipment, model or inspection database is connected.")


def _custody(root, role):
    main, side = _panels("custody")
    with main:
        st.subheader("Proposal receipts")
        st.caption(
            "Manifest JSON includes sensitive previews. Use an authorized file and "
            "independent version records."
        )
        upload = _upload("Proposal manifest JSON", "json", "manifest", "custody")
        current = _pin("Expected version ID", "head", "custody")
        parent = _pin("Parent version ID", "parent", "custody")
        st.caption("Up to 512 KiB. Leave the parent blank only for the first revision.")
        consent = st.checkbox(
            "I have permission to check this manifest.",
            key=_PREFIX + "consent",
            disabled=not upload,
            on_change=_forget,
            args=("custody",),
        )
        if st.button(
            "Check proposal", type="primary", disabled=not (upload and current and consent)
        ):
            _forget("custody")
            _authorize(root, role, "Data custody")
            access.require(root, "export", "dataset-proposal")
            try:
                # Never stamp a check that crossed midnight with the later date.
                checked_day = datetime.now(UTC).date()
                _put("custody", proposal_check.report(upload.getvalue(), current, parent or None))
                _put("checked_day", checked_day)
            except _FAILURES:
                st.error(
                    "Invalid or expired proposal. Check the manifest and receipts with "
                    "the custodian."
                )
    with side:
        st.subheader("Retention and approvals")
        if _get("custody") and _get("checked_day") != datetime.now(UTC).date():
            _forget("custody", "checked_day")
            st.info("UTC date changed. Check the proposal again.")
        report = _get("custody")
        if not report:
            st.write(
                "Review the earliest expiry across all revisions and any change of rights record."
            )
        elif report["status"] != "RECEIPTS_MATCH":
            st.error("Version receipts differ. Confirm the latest revision and its predecessor.")
        else:
            st.success("Version receipts match.")
            st.metric("Days until first expiry", str(report["days_until_first_expiry"]))
            st.table(
                [
                    {"Measure": label, "Count": report[k]}
                    for k, label in (
                        ("revision", "Revisions"),
                        ("records", "Records"),
                        ("added_records", "New records"),
                        ("revisions_due_first", "Due first"),
                        ("unattributed_revisions", "No approver alias"),
                    )
                ]
            )
            if report["rights_record_changed"]:
                st.warning("The rights record changed. Review the new terms separately.")
        st.caption("A match does not establish rights, independence or approval for training.")


def render(root, role):
    _authorize(root, role, "Status")
    profile = station_check.report(_get("approved"))
    signature = (role, profile["baseline_id"], profile["installation_status"])
    if signature != _get("signature"):
        _forget("operations", "verification", "series", "notices", *_RECOVERY_RESULTS)
        _put("signature", signature)
    cells = _summary(root, role, profile)
    _cards(cells)
    with st.container(horizontal=True, vertical_alignment="center", key="fv-health-tools"):
        tool = st.radio(
            "Station tools",
            _TOOLS[role],
            horizontal=True,
            key=_TOOL,
            label_visibility="collapsed",
            on_change=_forget,
            args=(*_TOOL_RESULTS, "series"),
        )
        st.button(
            "Clear session checks",
            key="fv_station_reset",
            icon=":material/restart_alt:",
            on_click=_reset,
        )
    _authorize(root, role, tool)
    if st.session_state.pop(_PREFIX + "focus", False):
        presentation.focus_workspace("Overview")
    if tool == "Status":
        _status(role, profile, cells)
    elif tool == "Operations":
        _operations(root, role, profile)
    elif tool == "Releases":
        _releases(root, role)
    elif tool == "Recovery status":
        recovery_ui.render(root, role, _panels("restore"))
    elif tool == "Recovery tests":
        _recovery(root, role)
    else:
        _custody(root, role)
    st.caption("Local checks · Results clear when you leave the center. No deployment approval.")


def _reset():
    previous = _get("overview") or st.session_state.get("fv_owner_dashboard")
    clear()
    if previous:
        _put("overview", previous)
    # Streamlit reuses the visible controls when their widget keys survive a rerun.
    # Send explicit values so the browser also resets its selection and pending text.
    _put("tool", "Status")
    _put("reference", "")
    _put("open", True)
