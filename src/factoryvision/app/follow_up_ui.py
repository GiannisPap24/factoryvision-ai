"""Follow-up stays with the selected local snapshot, separate from Human Review."""

from datetime import timedelta
from hashlib import sha256

from factoryvision.app.localized import st
from factoryvision.inference import follow_up as flow
from factoryvision.inference import inspection_access as access
from factoryvision.inference import visual_store as store


def summary(plan, today):
    due = f"Due {plan.due}"
    if not plan.pending:
        return f"{plan.state} · {plan.outcome} · Team {plan.team}"
    if plan.overdue(today):
        due = f"Overdue · Due {plan.due}"
    elif plan.due == today:
        due = "Due today"
    return f"{plan.state} · {due} · {plan.priority} · Team {plan.team}"


def _timeline(entry, key):
    count = len(entry.history)
    with st.expander(f"Follow-up history · {count}", type="compact"):
        st.caption("Latest first. Each change includes the assignment at that time.")
        offset = 0
        if count > 5:
            offset = 5 * (
                st.number_input("History page", 1, (count + 4) // 5, step=1, key=key + "page") - 1
            )
        for index in range(count - offset, max(0, count - offset - 5), -1):
            change = entry.history[index - 1]
            plan = change.plan
            outcome = f" · {plan.outcome}" if plan.outcome else ""
            st.markdown(f"**{index} · {plan.state}**{outcome} · {store.utc(change.stamp)}")
            st.caption(f"Team {plan.team} · {plan.priority} priority · Due {plan.due} UTC")


def _draft(entry, today, key):
    previous = entry.current
    states = flow.options(previous)
    target = states[0]
    if len(states) > 1:
        target = flow.State(
            st.selectbox(
                "Next status",
                [s.value for s in states],
                key=key + "step",
                help="Keep the current status to change the team, priority or due date.",
            )
        )
    if target == flow.State.RESOLVED:
        outcome = st.selectbox("Review outcome", flow.OUTCOMES, index=None, key=key + "outcome")
        return flow.Plan(target, previous.team, previous.priority, previous.due, outcome)
    last = flow.day(entry.expires) - timedelta(days=1)
    if last < today and (not previous or not previous.pending):
        st.warning("No full UTC day remains for a new deadline. Review the case expiry.")
        return None
    left, right = st.columns(2)
    team = left.number_input(
        "Assigned team",
        1,
        9999,
        value=previous.team if previous else None,
        step=1,
        key=key + "team",
        help="Anonymous team or shift number only. No personal identifiers.",
    )
    priority = right.selectbox(
        "Priority",
        flow.PRIORITIES,
        index=flow.PRIORITIES.index(previous.priority) if previous else 1,
        key=key + "priority",
    )
    due = previous.due if previous and previous.pending else min(today + timedelta(days=1), last)
    date = st.date_input(
        "Due by end of day (UTC)",
        value=due,
        min_value=min(today, due),
        max_value=last,
        format="YYYY-MM-DD",
        key=key + "due",
    )
    return flow.Plan(target, team, priority, date)


def _mark_attempt():
    st.session_state["fv_follow_attempt"] = True


def render(root, inventory, entry, context):
    previous = entry.current
    today = store.today()
    key = f"fv-follow-{inventory.token}-{entry.key}-{context}-{today}-"
    original = entry.info.decision.replace("_", " ").capitalize()
    st.caption(f"Original review · {original} · Revision {entry.info.revision}")
    if previous:
        _timeline(entry, key)
    else:
        st.caption("No follow-up assigned. Open a case to track it across shifts.")
    if not access.can("assign"):
        st.caption("Supervisors manage assignments and follow-up.")
        return
    if not st.toggle("Manage follow-up", key=key + "edit"):
        return
    with st.container(border=True, gap="small"):
        st.caption(
            "Use an anonymous team number. Changes expire with the case and leave "
            "the original review intact."
        )
        if inventory.schema_version % 10 == 1:
            st.caption(
                "First save upgrades this store for follow-up. Earlier app versions "
                "cannot open an upgraded store."
            )
        count = len(entry.history)
        if count == flow.MAX_CHANGES:
            st.warning("Follow-up history is full. This resolution is read-only.")
            return
        plan = _draft(entry, today, key)
        if plan is None:
            return
        error = flow.problem(previous, plan, today, entry.expires, count)
        if error:
            st.caption(error)
            return
        label = {
            flow.State.OPEN: "Open case",
            flow.State.REVIEW: "Start review",
            flow.State.RESOLVED: "Resolve case",
            flow.State.REOPENED: "Reopen case",
        }[plan.state]
        if previous and previous.state == plan.state:
            label = "Update assignment"
        st.markdown(f"**Save as {plan.state}** · Team {plan.team} · {plan.priority} priority")
        outcome = f" · {plan.outcome}" if plan.outcome else ""
        st.caption(f"Due {plan.due} UTC{outcome}")
        digest = key + sha256(repr(plan).encode()).hexdigest()
        confirmed = st.checkbox(
            f"I confirm local follow-up for case {entry.key[:12]}", key=digest + "confirm"
        )
        if st.button(
            label,
            key=digest + "save",
            disabled=not confirmed,
            type="primary",
            on_click=_mark_attempt,
        ):
            store.follow_up(root, inventory.token, entry.key, plan, confirmed=confirmed)
            st.session_state["fv_visual_message"] = (
                f"Case {entry.key[:12]} · {plan.state} saved. The work queue has refreshed."
            )
            st.session_state["fv_follow_selection"] = entry.key
            st.rerun()
