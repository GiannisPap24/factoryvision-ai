"""The inspection session is independent of the Demo diagnostics account."""

from datetime import UTC, datetime

from factoryvision.app import (
    appearance,
    blind_ui,
    dashboard_ui,
    demo_ui,
    language,
    presentation,
    recovery_ui,
    station_center,
)
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access

_SESSION = "fv_inspection_session"
_NOTICE = "fv_inspection_notice"
_ALIAS = "fv_inspection_alias"
_PASSWORD = "fv_inspection_password"


def close():
    access.logout(st.session_state.get(_SESSION))
    demo_ui.clear()
    greek = language.greek()
    dark = appearance.dark()
    st.session_state.clear()
    if greek:
        st.session_state[language.KEY] = "el"
    if dark:
        st.session_state[appearance.KEY] = "dark"


def _login(root):
    alias = st.session_state.pop(_ALIAS, "")
    password = st.session_state.pop(_PASSWORD, "")
    blind = st.session_state.pop("fv_blind_mode", False)
    close()
    try:
        st.session_state[_SESSION] = access.login(root, alias, password, blind=blind)
    except access.Denied:
        st.session_state["fv_blind_mode"] = blind
        st.session_state[_NOTICE] = "Sign-in failed. Check your details or try again in one minute."


def _form(root):
    with (
        st.container(horizontal=True, horizontal_alignment="center"),
        st.container(width=440, border=True, gap="small"),
    ):
        presentation.header()
        st.title("Station login")
        st.caption("Use your local inspection account. Diagnostics accounts are separate.")
        if message := st.session_state.pop(_NOTICE, None):
            st.error(message)
        st.checkbox(
            "Blind review only",
            key="fv_blind_mode",
            help="Review a crop without opening station results.",
        )
        with st.form("inspection-sign-in", clear_on_submit=True, border=False):
            st.text_input("Account ID", key=_ALIAS, max_chars=32, autocomplete="username")
            st.text_input(
                "Password",
                key=_PASSWORD,
                type="password",
                max_chars=128,
                autocomplete="current-password",
            )
            st.form_submit_button(
                "Sign in",
                on_click=_login,
                args=(root,),
                type="primary",
                width="stretch",
                icon=":material/login:",
            )
        st.caption("Sessions last 15 minutes. Five failed attempts pause sign-in for one minute.")
        with st.expander("Cannot sign in after a restore?"):
            recovery_ui.offline_help()


def _manage(root, action, target):
    account = st.session_state.get(_SESSION)
    alias = target or st.session_state.pop("fv_access_new", "")
    password = st.session_state.pop("fv_access_secret", "")
    confirm = st.session_state.pop("fv_access_confirm", "")
    try:
        if action == "Disable account":
            access.disable(root, account, alias)
        else:
            if password != confirm:
                raise access.Denied()
            access.provision(
                root,
                account,
                alias,
                st.session_state.get(f"fv_access_role_{target}"),
                password,
                replace=target is not None,
            )
        st.session_state[_NOTICE] = (True, "Inspection access updated.")
    except access.Denied:
        st.session_state[_NOTICE] = (False, "No change confirmed. Check the ID and passwords.")


def _accounts(root, rows):
    st.subheader("Manage accounts")
    st.caption(
        "Readers browse saved inspections. Operators also run, review and save. "
        "Supervisors also assign, extend retention, export and delete. "
        "Researchers compare packaged evidence only."
    )
    if message := st.session_state.pop(_NOTICE, None):
        (st.success if message[0] else st.error)(message[1])
    action = st.selectbox("Action", ["Add account", "Replace access", "Disable account"])
    target = None
    role = "reader"
    if action != "Add account":
        targets = [
            a
            for a, r, enabled in rows
            if r != "administrator" and (enabled or action == "Replace access")
        ]
        if not targets:
            st.caption("No eligible accounts.")
            return
        target = st.selectbox("Account to update", targets, index=None)
        if not target:
            return
        role = next(r for a, r, _ in rows if a == target)
        st.caption(f"Current role · {role.title()}")
        st.warning(
            "Existing sessions lose access. Replacing access enables the account "
            "with the new password and role."
        )
    with st.form(
        f"inspection-admin-{action}-{target}",
        border=False,
        clear_on_submit=True,
        enter_to_submit=False,
    ):
        if not target:
            st.text_input("New account ID", key="fv_access_new", max_chars=32)
            st.caption(
                "Use a unique anonymous ID. Start with a lowercase letter. "
                "Use 3–32 lowercase letters, digits or hyphens."
            )
        if action != "Disable account":
            st.selectbox(
                "Inspection role",
                access.ROLES,
                format_func=str.title,
                key=f"fv_access_role_{target}",
                index=access.ROLES.index(role),
            )
            st.text_input(
                "New password",
                type="password",
                key="fv_access_secret",
                max_chars=128,
                autocomplete="new-password",
            )
            st.text_input(
                "Confirm password",
                type="password",
                key="fv_access_confirm",
                max_chars=128,
                autocomplete="new-password",
            )
            st.caption("Use a unique password of 15–128 characters.")
        st.form_submit_button(action, on_click=_manage, args=(root, action, target), type="primary")


def _admin(root, account):
    presentation.header()
    if station_center.opened("administrator"):
        presentation.page_header(
            "Station Health Center",
            "Maintenance and recovery",
            "Local station",
            action=lambda: station_center.toggle("administrator"),
        )
        station_center.render(root, "administrator")
        return
    st.title("Inspection access")
    station_center.toggle("administrator")
    st.caption("Administration only. Inspection results and images are unavailable.")
    dashboard_ui.station(root, "administrator")
    rows = access.roster(root, account)
    left, right = st.columns(2)
    with left, st.container(border=True):
        _accounts(root, rows)
    with right, st.container(border=True):
        st.subheader("Accounts")
        presentation.table(
            [
                {"Account": a, "Role": r.title(), "Status": "Active" if e else "Disabled"}
                for a, r, e in rows
            ],
            "inspection-accounts",
        )
    st.subheader("Recent activity")
    st.caption(
        "Latest 1,024 events · UTC · References are shortened fingerprints. "
        "Authorized means the permission check passed. The action may still have failed."
    )
    if st.toggle("Show activity"):
        events = access.activity(root, account)
        page = st.selectbox("Activity page", range(1, (len(events) + 24) // 25 + 1))
        presentation.table(
            [
                {
                    "UTC": datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d %H:%M:%S"),
                    "Account": a,
                    "Action": action,
                    "Status": result,
                    "Reference": target or "—",
                }
                for t, a, action, result, target in events[25 * (page - 1) : 25 * page]
            ],
            "inspection-activity",
        )


def _expire():
    close()
    st.session_state[_NOTICE] = "Session ended or access unavailable. Sign in again."
    st.rerun()


@st.fragment(run_every=10)
def _watch(root):
    try:
        access.identity(root, st.session_state.get(_SESSION))
    except access.Denied:
        _expire()


def render(root, workbench, *args):
    account = st.session_state.get(_SESSION)
    if account is None:
        if access.protected(root):
            with st.container(key="fv-shell"):
                _form(root)
        else:
            workbench(*args)
        return
    try:
        with access.bind(root, account) as (alias, role):
            _watch(root)
            with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                st.markdown(
                    language.message("**{}** · {}", language.label(role.title()), alias),
                    width="content",
                )
                st.button(
                    "Sign out of station",
                    key="fv_station_logout",
                    icon=":material/logout:",
                    on_click=close,
                )
                st.caption(
                    "15 min · Sign out before handover. Session results and notes will clear."
                )
            if role == "blind":
                with st.container(key="fv-shell", gap="small"):
                    presentation.header()
                    blind_ui.session(root)
            elif role == "administrator":
                with st.container(key="fv-shell", gap="small"):
                    _admin(root, account)
            else:
                workbench(*args)
    except access.Denied:
        _expire()
