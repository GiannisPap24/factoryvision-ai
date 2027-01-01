"""An explicit local restore check. The owner workspace shows examples only."""

from factoryvision.app import language, presentation
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import recovery_status as recovery
from factoryvision.inference.visual_store import utc

_OUTCOMES = {
    "complete": (
        "Restore confirmed",
        "Keep the station isolated. Verify the separate copy and review access before handover.",
    ),
    "interrupted": (
        "Activation interrupted",
        "Leave all accounts disabled. Preserve this destination "
        "and verify the copy before a new drill in an empty location.",
    ),
    "unconfirmed": (
        "Activation unconfirmed",
        "The local receipt or audit entry is missing. Compare with the original copy offline.",
    ),
    "data_changed": (
        "Restored data have changed",
        "Preserve later inspections and deletions. Reconcile the differences before any handover.",
    ),
    "access_changed": (
        "Access has changed",
        "Review enabled accounts and role changes in administration before handover.",
    ),
    "expired": (
        "Copy deadline reached",
        "Follow the retention policy. Ask the custodian for a current authorized copy.",
    ),
    "not_restored": (
        "No restore recorded here",
        "Check that you opened the isolated destination. "
        "The source station has its own backup history.",
    ),
    "migration": (
        "Station migration",
        "Use the separate migration receipt and handover procedure.",
    ),
    "unavailable": (
        "Check unavailable",
        "Keep the destination offline. Preserve all files, including "
        "any journal, for investigation.",
    ),
}


def _example(status, *, admin=1, operator=0):
    return recovery.Report(
        status,
        data_match=status != "data_changed",
        access_match=not operator if admin else None,
        counts=(
            ("administrator", admin, 1 - admin),
            ("reader", 0, 1),
            ("operator", operator, 2 - operator),
            ("supervisor", 0, 1),
            ("researcher", 0, 0),
        ),
    )


_EXAMPLES = {
    "Confirmation lost": _example("complete"),
    "Interrupted before activation": _example("interrupted", admin=0),
    "New inspection records": _example("data_changed"),
    "Operator enabled": _example("access_changed", operator=1),
    "Missing evidence": recovery.Report("unconfirmed"),
    "Unreadable destination": recovery.Report("unavailable"),
}


def _show(report):
    title, guidance = _OUTCOMES[report.status]
    if report.status == "complete":
        st.success(title)
    elif report.status in ("not_restored", "migration"):
        st.info(title)
    else:
        st.warning(title)
    if report.activated:
        st.caption(
            language.message("Administrator activated · {}", utc(report.activated * 1_000_000))
        )
    if report.data_match is not None:
        checks = [
            {"Check": "Inspection data", "Result": "Match" if report.data_match else "Changed"},
            {
                "Check": "Account access",
                "Result": "All disabled"
                if report.access_match is None
                else "Match"
                if report.access_match
                else "Changed",
            },
        ]
        presentation.table(checks, "recovery-checks")
    st.write(guidance)


def render(root, role, panels):
    main, side = panels
    report = None
    with main:
        st.subheader("Recovery Status Center")
        if role == "owner":
            st.info(
                "Example only. Sign in as administrator on the restored station for a live check."
            )
            example = st.selectbox(
                "Example scenario", tuple(_EXAMPLES), key="fv_hc_restore_example"
            )
            report = _EXAMPLES[example]
        else:
            st.caption(
                "Compare inspection data and account access with the local activation receipt."
            )
            if st.button(
                "Check restored station",
                key="fv_hc_check_restore",
                type="primary",
                icon=":material/fact_check:",
            ):
                try:
                    with st.spinner("Reading the protected station…"):
                        report = recovery.inspect(root)
                except backup.Unavailable:
                    report = recovery.Report("unavailable")
                if access.dashboard_role(root) != "administrator":
                    raise access.Denied()
        if report:
            _show(report)
        st.caption("Read only. No account changes, restore or handover approval.")
    with side:
        if report and report.counts:
            st.subheader("Example accounts by role" if role == "owner" else "Accounts by role")
            presentation.table(
                [
                    {"Role": name, "Enabled": active, "Disabled": off}
                    for name, active, off in report.counts
                ],
                "recovery-roles",
            )
            st.caption("A successful restore activates only the administrator.")
        else:
            st.subheader("Initial access")
            st.write("A successful restore activates only the administrator.")
            st.caption(
                "All inspection roles start disabled. Review permissions before granting access."
            )
        with st.expander("Cannot sign in after a restore?"):
            offline_help()
            st.code(
                "python -I -m factoryvision.inspection_backup status --help",
                language=None,
                wrap_lines=True,
            )


def offline_help():
    st.write(
        "Stop the app. Ask the custodian to run the read-only status check "
        "in a private console with the original copy."
    )
    st.caption("Keep the recovery key out of the browser and command line.")
