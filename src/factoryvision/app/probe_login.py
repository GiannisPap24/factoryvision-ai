"""Sign-in and account controls for a shared synthetic diagnostics workspace."""

import os
from datetime import UTC, datetime

from factoryvision.app import language, readiness_ui
from factoryvision.app.localized import st
from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_archive, probe_audit, probe_client

_PREVIEW = "fv_archive_preview"
_ARCHIVE_RESULT = "fv_archive_result"
_SESSION = "fv_probe_session"
_NOTICE = "fv_probe_notice"
_PASSWORD = "fv_probe_password"
_NEW = "fv_probe_new_password"
_CONFIRM = "fv_probe_confirm_password"


def session():
    return st.session_state.get(_SESSION)


def clear():
    accounts.logout(st.session_state.pop(_SESSION, None))
    for key in (
        _PREVIEW,
        _ARCHIVE_RESULT,
        _NOTICE,
        _PASSWORD,
        _NEW,
        _CONFIRM,
        "fv_probe_readiness",
        "fv_probe_alias",
        "fv_probe_new_alias",
        "fv_probe_role",
    ):
        st.session_state.pop(key, None)


def _login(root):
    alias = st.session_state.pop("fv_probe_alias", "")
    secret = st.session_state.pop(_PASSWORD, "")
    try:
        if session() is None:
            st.session_state[_SESSION] = accounts.login(root, alias, secret)
    except accounts.Denied:
        st.session_state[_NOTICE] = (
            False,
            "Sign-in unavailable. Check your details or wait a minute and try again.",
        )


def _notice():
    message = st.session_state.pop(_NOTICE, None)
    if message:
        (st.success if message[0] else st.error)(message[1])


def _form(root):
    st.caption(
        "Sign in to run checks, review history or manage access. Use your diagnostics account."
    )
    _notice()
    with st.form("fv_probe_login", clear_on_submit=True, border=False):
        st.text_input("Account ID", key="fv_probe_alias", max_chars=32, autocomplete="username")
        st.text_input(
            "Diagnostics password",
            type="password",
            key=_PASSWORD,
            max_chars=128,
            autocomplete="current-password",
        )
        st.form_submit_button(
            "Sign in", on_click=_login, args=(root,), type="primary", icon=":material/login:"
        )
    st.caption("Five failed attempts pause sign-in for one minute.")


def _manage(root, action, target):
    _cancel_preview()
    alias = st.session_state.pop("fv_probe_new_alias", "") if target is None else target
    password = st.session_state.pop(_NEW, "")
    confirm = st.session_state.pop(_CONFIRM, "")
    try:
        if action == "Disable account":
            accounts.disable(root, session(), alias)
        else:
            if (
                not accounts.valid_alias(alias)
                or not accounts.valid_password(password)
                or password != confirm
            ):
                st.session_state[_NOTICE] = (
                    False,
                    "Check the ID and enter matching passwords of 15–128 characters.",
                )
                return
            accounts.provision(
                root,
                session(),
                alias,
                st.session_state["fv_probe_role"],
                password,
                replace=target is not None,
            )
        st.session_state[_NOTICE] = (
            True,
            "Account disabled."
            if action == "Disable account"
            else "Account saved. Sign in with the new password.",
        )
    except accounts.Denied:
        st.session_state[_NOTICE] = (
            False,
            "Access change refused. Check the account and your session.",
        )


def _preview_archive(root):
    st.session_state[_PREVIEW] = probe_client.archive_activity(root, session())


def _archive(root):
    preview = st.session_state.pop(_PREVIEW, None)
    if preview is None:
        return
    committed = probe_client.archive_activity(root, session(), confirm=preview)
    st.session_state[_ARCHIVE_RESULT] = committed is not None


def _retention(root):
    with st.expander("Activity retention"):
        st.caption(
            "Review after 90 days or when 50 reviews remain. No automatic deletion. "
            "Archiving moves all current activity records to an encrypted local file."
        )
        if probe_audit.REFERENCE_ENVIRONMENT in os.environ:
            st.info("Archiving is unavailable during retained copy review.")
            return
        if not os.environ.get(probe_archive.ENVIRONMENT):
            st.info(
                "The station owner must set FACTORYVISION_PROBE_ARCHIVE_DIR to a separate "
                "private local folder before launch."
            )
            return
        st.caption(
            "Keep every file with the original Windows profile and account database. "
            "Losing access to an archive blocks new work and the timeline."
        )
        if _ARCHIVE_RESULT in st.session_state:
            if st.session_state.pop(_ARCHIVE_RESULT):
                st.success("Archive verified. The activity timeline is preserved.")
            else:
                st.error(
                    "Archive not confirmed. Preserve all files. Check storage and "
                    "preview again before taking any action."
                )
        st.button(
            "Preview archive",
            icon=":material/manage_search:",
            on_click=_preview_archive,
            args=(root,),
        )
        if _PREVIEW not in st.session_state:
            return
        plan = st.session_state[_PREVIEW]
        if plan is None:
            st.error(
                "Preview unavailable. Check for active or unresolved requests, a missing "
                "archive, an occupied file or a full archive set. Preserve all files."
            )
        elif not plan.rows:
            st.caption("No active records to archive.")
        else:
            st.markdown(f"**Archive {plan.number} of {probe_archive.MAX_FILES}**")
            records = "record" if plan.rows == 1 else "records"
            slots = "slot" if plan.reviews == 1 else "slots"
            st.write(f"{plan.rows} stored {records} · {plan.reviews} review {slots} to free")
            if plan.number == probe_archive.MAX_FILES:
                st.warning("Last available archive. Existing files cannot be overwritten.")
            st.caption(
                "The record count includes any initial journal binding. "
                "Request slots do not reset. No file has been written yet."
            )
            if plan.due:
                st.warning("An archive review is due.")
            else:
                st.caption("Early archive · The review threshold has not been reached.")
            with st.container(horizontal=True, gap="small"):
                st.button(
                    "Confirm archive", icon=":material/archive:", on_click=_archive, args=(root,)
                )
                st.button("Cancel preview", on_click=_cancel_preview)


def _cancel_preview():
    st.session_state.pop(_PREVIEW, None)


def _admin(root):
    rows = accounts.roster(root, session())
    st.caption("Manage local access. This role cannot run checks or review diagnostic history.")
    _notice()
    _retention(root)
    with st.expander(f"Accounts · {len(rows)}"):
        st.table(
            [
                {
                    "Account": alias,
                    "Role": role.title(),
                    "Status": "Active" if enabled else "Disabled",
                }
                for alias, role, enabled in rows
            ]
        )
    action = st.selectbox("Account action", ["Add account", "Replace access", "Disable account"])
    target = None
    if action != "Add account":
        targets = [
            alias
            for alias, role, enabled in rows
            if role != "administrator" and (enabled or action == "Replace access")
        ]
        if not targets:
            st.caption("No eligible accounts.")
            return
        target = st.selectbox("Manage account", targets, index=None)
        if not target:
            return
        st.caption(
            language.message(
                "{} {}",
                language.message("Existing sessions for {} lose access.", target),
                language.label(
                    "Replacing access enables the account with a new role and password."
                    if action == "Replace access"
                    else "The account will be disabled."
                ),
            )
        )
    with st.form(
        f"fv_probe_manage_{action}_{target}",
        border=False,
        clear_on_submit=True,
        enter_to_submit=False,
    ):
        if target is None:
            st.text_input("New account ID", key="fv_probe_new_alias", max_chars=32)
            st.caption("Use 3–32 lowercase letters, digits or hyphens. Start with a letter.")
        if action != "Disable account":
            st.selectbox(
                "Access role",
                ["operator", "supervisor"],
                format_func=str.title,
                key="fv_probe_role",
            )
            st.caption("Operators run checks. Supervisors review records without running checks.")
            st.text_input(
                "New password",
                key=_NEW,
                type="password",
                max_chars=128,
                autocomplete="new-password",
            )
            st.text_input(
                "Confirm password",
                key=_CONFIRM,
                type="password",
                max_chars=128,
                autocomplete="new-password",
            )
            st.caption("Use a unique diagnostics password of 15–128 characters.")
        st.form_submit_button(action, on_click=_manage, args=(root, action, target))


def _expire(close):
    close()
    st.session_state[_NOTICE] = (False, "Session ended. Sign in again to continue.")
    st.rerun()


@st.fragment(run_every=10)
def _watch(root, close):
    try:
        accounts.identity(root, session())
    except accounts.Denied:
        _expire(close)


def gate(root, close):
    """Render the account boundary. An unconfigured workspace keeps owner-only mode."""
    if session() is None:
        if not accounts.protected(root):
            return "owner"
        _form(root)
        return None
    try:
        alias, role = accounts.identity(root, session())
        _watch(root, close)
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.write(language.message("**{}** · {}", language.label(role.title()), alias))
            st.button("Sign out", icon=":material/logout:", on_click=close)
        st.caption("15-minute session · Leaving Demo signs you out.")
        restored = accounts.recovery_info(root, session())
        if restored:
            reference, stamp, count = restored
            date = datetime.fromtimestamp(stamp, UTC).strftime("%Y-%m-%d %H:%M:%S")
            st.info(
                f"Restored station · Recovery time {date} UTC · Backup {reference[:12]}. "
                f"{count} {'request' if count == 1 else 'requests'} imported. "
                "Earlier work was not run again. "
                "Keep original evidence separate from this station's log."
            )
        if role == "administrator":
            readiness_ui.render(root, session())
            _admin(root)
            return None
        return role
    except accounts.Denied:
        _expire(close)


def check_panel(root, close):
    try:
        accounts.require(root, session(), "operator")
    except accounts.Denied:
        _expire(close)
