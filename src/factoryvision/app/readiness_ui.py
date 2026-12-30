"""Historical diagnostics recovery status. No secrets or backup uploads in the UI."""

from datetime import UTC, datetime

from factoryvision.app.localized import st
from factoryvision.inference import probe_readiness


def _utc(stamp):
    return datetime.fromtimestamp(stamp, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def render(root, session):
    if not st.toggle("Recovery readiness", key="fv_probe_readiness"):
        return
    with st.container(border=True, gap="small"):
        st.markdown("**Synthetic diagnostics only**")
        st.caption("Inspection cases, images and inspection accounts have separate backups.")
        st.button("Refresh recovery status")
        health = probe_readiness.health(root, session)
        st.caption("Read " + _utc(datetime.now(UTC).timestamp()))
        st.markdown("**Free space**")
        for label, free in health.storage:
            value = f"{free / 2**30:,.2f} GiB" if free is not None else "Unavailable"
            st.write(f"{label} · {value}")
        if any(not size for _, size in health.storage):
            st.warning("Check unavailable or full storage before maintenance.")
        st.caption(
            "Locations may share a drive. Free space alone cannot predict a successful restore."
        )
        st.markdown("**Diagnostic history**")
        if health.history == "consistent":
            st.write("Local records and the independent event log agree.")
        elif health.history == "disabled":
            st.caption("Independent logging is not configured.")
        elif health.history == "empty":
            st.caption("No diagnostic requests recorded yet.")
        else:
            st.warning("History unavailable. Keep the original files for review.")
        st.markdown("**Last recorded recovery point**")
        if health.status == "unrecorded":
            st.info("No independent check recorded. A backup file alone cannot verify recovery.")
        elif health.status == "unavailable":
            st.warning("Status unavailable. Check the original profile, log and archives.")
        elif health.status == "changed":
            st.warning("Diagnostic contents changed. Check a new backup and retained log offline.")
        else:
            st.info("Portable diagnostic contents match the recorded check.")
        if health.point:
            point = health.point
            st.write(f"Backup · {_utc(point.created)}")
            st.write(f"Checked · {_utc(point.checked)}")
            st.caption(f"Retained log · {point.events} events matched at verification")
            if point.drilled:
                st.write(f"Isolated restore drill passed · {_utc(point.drilled)}")
            else:
                st.write("Restore drill · No recorded pass for this backup")
        st.caption(
            "This record cannot verify present custody or a replacement machine. "
            "Never enter a recovery key in the workbench."
        )
        with st.expander("How to verify offline", type="compact"):
            st.write(
                "Stop the workbench. Use the private diagnostics console in the original "
                "workspace with the latest independent fingerprint and a complete retained log."
            )
            st.code("python -I -m factoryvision.probe_backup readiness --help", language="shell")
            st.caption("Use --scratch with a private folder for an inactive restore drill.")
