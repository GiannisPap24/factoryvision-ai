"""A metadata-only view. A filter is never an access-control boundary."""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256

from factoryvision.app.localized import st
from factoryvision.inference import follow_up as flow
from factoryvision.inference import visual_case as case
from factoryvision.inference import visual_store as store
from factoryvision.inference.review import Decision

_CATEGORIES = {"Cashew": "cashew", "MetalParts": "metalparts"}
_DECISIONS = {
    v.value.replace("_", " ").capitalize(): v.value for v in Decision if v != Decision.NOT_REVIEWED
}


def awaiting(entry):
    return entry.current is None and entry.info.decision == Decision.NEEDS_FURTHER_REVIEW


def pending(entry):
    return entry.current is not None and entry.current.pending


def _order(entry):
    plan = entry.current
    return (plan.due, flow.PRIORITIES.index(plan.priority), entry.saved, entry.key)


@dataclass(frozen=True)
class Expiry:
    kind: str
    deadline: int
    window: int

    @property
    def label(self):
        return "within 24 hours" if self.window == 1 else f"within {self.window} days"


def expiry(entry, now):
    # A retained crop always expires before its parent case.
    deadline = entry.photo_until if entry.has_crop else entry.expires
    remaining = deadline - now
    for days in (1, 7, 14):
        if 0 < remaining <= days * store.DAY:
            return Expiry("Crop" if entry.has_crop else "Case", deadline, days)
    return None


def _expiring(entries, now):
    notices = {e.key: alert for e in entries if (alert := expiry(e, now))}
    rows = sorted(
        (e for e in entries if e.key in notices),
        key=lambda e: (notices[e.key].deadline, e.key),
    )
    if rows:
        first = notices[rows[0].key]
        crops = sum(n.kind == "Crop" for n in notices.values())
        unfinished = sum(
            notices[e.key].kind == "Case" and (pending(e) or awaiting(e)) for e in rows
        )
        hint = (
            ""
            if st.session_state.get("fv_work_queue") == "Expiring soon"
            else " Choose Expiring soon in Work queue to review."
        )
        st.warning(
            f"Expiring soon · Crops {crops} · Cases {len(rows) - crops} · "
            f"Cases with unfinished work {unfinished}. Next expiry {first.label}.{hint}"
        )
    return rows


def _queue(entries, scope, now):
    today = flow.day(now)
    active = sorted((e for e in entries if pending(e)), key=_order)
    overdue = [e for e in active if e.current.overdue(today)]
    triage = sorted((e for e in entries if awaiting(e)), key=lambda e: (e.saved, e.key))
    groups = {
        "All cases": entries,
        "Shift handover": active,
        "Overdue": overdue,
        "Due today": [e for e in active if e.current.due == today],
        "Awaiting triage": triage,
        "Resolved": [e for e in entries if e.current and not e.current.pending],
    }
    cells = "".join(
        f"<div><dt>{label}</dt><dd>{len(rows)}</dd></div>"
        for label, rows in (("Pending", active), ("Overdue", overdue), ("Awaiting triage", triage))
    )
    st.html(f'<dl class="fv-readings">{cells}</dl>')
    groups["Expiring soon"] = _expiring(entries, now)
    queue = st.selectbox("Work queue", list(groups), key="fv_work_queue")
    rows = groups[queue]
    st.caption(
        f"{len(rows)} of {len(entries)} · {today} UTC · Overdue is included in pending. "
        "Review requests without a team await triage."
    )
    if queue == "Expiring soon":
        # The window can gain entries without a write, even on the same UTC day.
        scope += sha256(repr([e.key for e in rows]).encode()).hexdigest()
        st.caption(
            "Next 14 days, earliest expiry first. Refresh to check the time. "
            "Open work expires with the case. Pinning never extends a crop."
        )
    if queue == "Shift handover":
        st.caption(
            "Pending cases by earliest deadline, then highest priority. Filter by team above."
        )
    if not rows:
        st.info("No visual cases match these filters. Check the work queue and library filters.")
    if queue != "All cases":
        scope += f"-queue-{queue}-{today}"
    return rows, scope


@dataclass(frozen=True)
class Filters:
    product: str | None = None
    setup: int | None = None
    part: int | None = None
    tag: str | None = None
    decision: str | None = None
    reference: bool | None = None
    source: str | None = None
    inspection: str | None = None
    start: date | None = None
    end: date | None = None
    follow_up: bool = False
    state: str | None = None
    team: int | None = None
    priority: str | None = None

    @property
    def scope(self):
        return sha256(repr(self).encode()).hexdigest()

    def accepts(self, entry):
        info = entry.info
        saved = date.fromisoformat(store.utc(entry.saved)[:10])
        return (
            all(
                want is None or want == actual
                for want, actual in (
                    (self.state, entry.current.state if entry.current else "Unassigned"),
                    (self.team, entry.current.team if entry.current else None),
                    (self.priority, entry.current.priority if entry.current else None),
                    (self.product, info.evidence.category),
                    (self.setup, info.setup),
                    (self.part, info.part),
                    (self.tag, info.tag),
                    (self.decision, info.decision),
                    (self.reference, entry.pinned is not None),
                    (self.source, info.source),
                    (self.inspection, info.evidence.inspection_id),
                )
            )
            and (self.start is None or saved >= self.start)
            and (self.end is None or saved <= self.end)
        )

    def apply(self, entries):
        rows = [e for e in entries if self.accepts(e)]
        if self.follow_up:
            rows.sort(key=lambda e: (not (pending(e) or awaiting(e)), e.saved, e.key))
        return rows


def _filters(entries):
    with st.container(border=True, gap="small"):
        st.caption(
            "Filters apply together to browsing and saved map searches. "
            "Pinning and deletion here affect only the selected case."
        )
        left, right = st.columns(2)
        state = left.selectbox(
            "Follow-up status",
            ["Unassigned", *(s.value for s in flow.State)],
            index=None,
            placeholder="All statuses",
        )
        team = right.number_input("Filter by team", 1, 9999, value=None, step=1)
        priority = left.selectbox(
            "Filter by priority", flow.PRIORITIES, index=None, placeholder="All priorities"
        )
        product = left.selectbox(
            "Product", list(_CATEGORIES), index=None, placeholder="All products"
        )
        source = right.selectbox("Case source", case.SOURCES, index=None, placeholder="All sources")
        setup = left.number_input("Filter by setup group", 1, 999999, value=None, step=1)
        part = right.number_input("Filter by part group", 1, 999999, value=None, step=1)
        tag = left.selectbox(
            "Observation",
            (*case.TAGS, "Unclassified observation"),
            index=None,
            placeholder="All observations",
        )
        decision = right.selectbox(
            "Review state",
            list(_DECISIONS),
            index=None,
            placeholder="All decisions",
            help="Original Human Review decision at save time.",
        )
        start = left.date_input("Saved from (UTC)", value=None, format="YYYY-MM-DD")
        end = right.date_input("Saved through (UTC)", value=None, format="YYYY-MM-DD")
        reference = left.selectbox(
            "Reference status", ["Reference", "Standard case"], index=None, placeholder="All cases"
        )
        inspection = None
        if source == "Batch":
            groups = {e.info.evidence.inspection_id for e in entries if e.info.source == "Batch"}
            inspection = right.selectbox(
                "Batch review ID", sorted(groups), index=None, placeholder="All batch reviews"
            )
        urgent = st.toggle("Follow-up first, oldest saved first")
        if start and end and start > end:
            st.warning("Choose an end date on or after the start date.")
        return Filters(
            _CATEGORIES.get(product),
            setup,
            part,
            tag,
            _DECISIONS.get(decision),
            None if reference is None else reference == "Reference",
            source,
            inspection,
            start,
            end,
            urgent,
            state,
            team,
            priority,
        )


def browse(entries, now):
    active = st.toggle("Filter case library", key="fv_library_filters")
    if not active:
        return _queue(entries, "", now)
    filters = _filters(entries)
    rows = filters.apply(entries)
    follow = sum(pending(e) or awaiting(e) for e in rows)
    st.caption(
        f"Showing {len(rows)} of {len(entries)} · Follow-up {follow} · "
        f"Distinct part groups {len({e.info.part for e in rows})}. "
        "Turn off filters and choose All cases to reset the library."
    )
    return _queue(rows, filters.scope, now)
