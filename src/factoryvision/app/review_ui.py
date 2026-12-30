"""Session-only review controls shared by inspection, batch and synthetic demo."""

from dataclasses import dataclass, field, replace
from uuid import uuid4

from factoryvision.app import (
    activity,
    memory_ui,
    presentation,
    retrieval_ui,
    trace_ui,
    visual_memory_ui,
)
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import review
from factoryvision.inference.reporting import ReportInvalid, create_report

RERUN_NOTICE = (
    "Running inspection again, even with the same image, replaces the current results "
    "and clears saved Human Review history and unsaved edits. "
    "Save any edits and download Human Review exports before running again."
)


def rerun_message():
    if access.can("export"):
        return RERUN_NOTICE
    return (
        "Running again replaces the current results and clears all review notes and edits. "
        "Save any permitted visual case before continuing."
    )


@dataclass(frozen=True)
class Bundle:
    source: object = field(repr=False)
    records: tuple[review.ReviewRecord, ...]
    # Fresh native widget identities per source, including after clear/reopen.
    # This UI-only token is never exported and stays stable through Save/reruns.
    generation: str = field(default_factory=lambda: uuid4().hex)
    opened: str = field(default_factory=review.utc_now)
    lookup: memory_ui.Lookup | None = field(default=None, repr=False)
    production: dict = field(default_factory=dict, repr=False)


def clear(scope=None):
    prefix = "fv_review_" + (scope + "_" if scope else "")
    for key in list(st.session_state):
        if key.startswith(prefix):
            st.session_state.pop(key, None)


def _jump(key, images):
    if images:
        st.session_state["fv_review_batch_jump"] = images[st.session_state[key]]


def _choose(key, index, images):
    st.session_state[key] = index
    _jump(key, images)


def _queue(records, current, prefix, images):
    if len(records) < 2:
        return
    with st.container(horizontal=True, gap="small"):
        for label, decision in (
            ("Next pending", review.Decision.NOT_REVIEWED),
            ("Next follow-up", review.Decision.NEEDS_FURTHER_REVIEW),
        ):
            matches = [i for i, record in enumerate(records) if record.decision == decision]
            remaining = [i for i in matches if i != current]
            target = next((i for i in remaining if i > current), next(iter(remaining), None))
            st.button(
                f"{label} · {len(matches)}",
                key=prefix + "next_" + decision.value,
                disabled=target is None,
                on_click=_choose,
                args=(prefix + "selection", target, images),
            )
    st.caption(
        "Counts include the current result. Follow-up means NEEDS_FURTHER_REVIEW. "
        "Only saved decisions affect these counts."
        + ("" if images else " Save edits before moving to another result.")
    )


def review_timeline(bundle, widget_prefix):
    events = [
        {
            "UTC time": event.reviewed_at_utc,
            "Image": record.evidence.image_id,
            "Model": record.evidence.model_id or "Synthetic",
            "Revision": number,
            "Previous": record.history[number - 2].decision.value if number > 1 else "—",
            "Decision": event.decision.value,
            "Current": number == len(record.history),
        }
        for record in bundle.records
        for number, event in enumerate(record.history, 1)
    ]
    if not events:
        return
    with st.expander("Review timeline"):
        st.caption("Saved revisions in this session, newest first. Filters affect only this view.")
        decisions = st.multiselect(
            "Filter by decision",
            [d.value for d in review.Decision],
            key=widget_prefix + "timeline_decisions",
        )
        current_only = st.checkbox("Current decisions only", key=widget_prefix + "timeline_current")
        changes_only = st.checkbox(
            "Decision changes only",
            key=widget_prefix + "timeline_changes",
            help="Compare saved revisions. Excludes first decisions and note-only edits.",
        )
        filtered = [
            row
            for row in events
            if (not decisions or row["Decision"] in decisions)
            and (not current_only or row["Current"])
            and (not changes_only or row["Revision"] > 1 and row["Decision"] != row["Previous"])
        ]
        if filtered:
            filtered.sort(key=lambda row: (row["UTC time"], row["Revision"]), reverse=True)
            presentation.table(filtered, "review-timeline")
        else:
            st.caption("No saved revisions match these filters.")


def _discard(prefix, index, record):
    st.session_state[prefix + f"decision_{index}"] = record.decision
    st.session_state[prefix + f"note_{index}"] = record.comment
    st.session_state[prefix + "drafts"].pop(index, None)


def _remember(prefix, index, record):
    """Keep edits on their own image across tab changes. Never cache rejected note text."""
    drafts = st.session_state[prefix + "drafts"]
    decision = st.session_state[prefix + f"decision_{index}"]
    note = st.session_state[prefix + f"note_{index}"]
    if (decision, note) == (record.decision, record.comment):
        drafts.pop(index, None)
        return
    try:
        review.comment_valid(note)
    except review.ReviewInvalid:
        return
    drafts[index] = (decision, note)


def _editor(record, prefix, index, linked):
    initial = (record.decision, record.comment)
    changes = {}
    if linked:
        drafts = st.session_state.setdefault(prefix + "drafts", {})
        initial = drafts.get(index, initial)
        changes = dict(on_change=_remember, args=(prefix, index, record))
    # Keep unsaved edits in keyed widgets across language changes. Only
    # the explicit save button creates a revision or alters an export.
    with st.container(border=not linked):
        decision = st.selectbox(
            "Human decision",
            list(review.Decision),
            index=list(review.Decision).index(initial[0]),
            key=prefix + f"decision_{index}",
            **changes,
        )
        note = st.text_area(
            "Review note (optional)",
            value=initial[1],
            max_chars=review.MAX_COMMENT,
            key=prefix + f"note_{index}",
            **changes,
        )
        saved = st.button("Save human review", key=prefix + f"save_{index}")
    return decision, note, saved


def render(scope, source, category=None, *, root=None, batch_image=None):
    if source is None or (scope != "demo" and not access.can("review")):
        clear(scope)
        return
    prefix = "fv_review_" + scope + "_"
    try:
        bundle = st.session_state.get(prefix + "bundle")
        pending = st.session_state.pop(prefix + "production", None)
        if pending is not None or not isinstance(bundle, Bundle) or bundle.source is not source:
            lookup = st.session_state.pop(prefix + "lookup", None)
            clear(scope)
            if scope == "batch":
                records = review.batch_records(create_report(source))
            elif scope == "demo":
                records = review.demo_records(source)
            else:
                records = review.single_records(source, category)
            bundle = Bundle(source, records, lookup=lookup, production=pending or {})
            st.session_state[prefix + "bundle"] = bundle
        if not bundle.records:
            st.info("No successful result is available for human review.")
            return
        review.document(bundle.records)
    except (review.ReviewInvalid, ReportInvalid, ValueError, AttributeError, TypeError):
        clear(scope)
        st.error("Human review unavailable: result validation failed. Clear and retry.")
        return

    if (
        scope == "single"
        and root is not None
        and len(bundle.records) == 1
        and st.session_state.get("active_page") == "Image inspection"
    ):
        retrieval_ui.current(root, bundle, prefix + bundle.generation + "_")
    st.subheader("Human review" if scope != "demo" else "Synthetic review practice")
    st.caption(review.NOTICE)
    if scope == "demo":
        st.info(
            "Simulated workflow only. Review the validation example; no model prediction exists."
        )
    st.caption(
        (
            "Session-only notes. Explicit exports include notes and revision history. "
            if scope == "demo" or access.can("export")
            else "Notes disappear on sign-out. "
        )
        + "Keep private information out of notes. We reject common paths, contact details "
        "and credentials. These checks can miss sensitive data."
    )
    widget_prefix = prefix + bundle.generation + "_"
    images = ()
    selection = widget_prefix + "selection"
    if scope == "batch" and batch_image is not None:
        images = tuple(r.evidence.image_id for r in bundle.records)
        if images.count(batch_image) != 1:
            st.error("Review unavailable. Check the selected batch image and refresh.")
            return
        st.session_state["fv_review_batch_current"] = batch_image
        if st.session_state.get(selection, 0) != images.index(batch_image):
            st.session_state[selection] = images.index(batch_image)
        st.caption(
            "Image evidence follows this selection. Valid drafts stay with each image "
            "in this session."
            + (" Only saved reviews are exported." if access.can("export") else "")
        )
    index = st.selectbox(
        "Result to review",
        range(len(bundle.records)),
        format_func=lambda i: (
            bundle.records[i].evidence.image_id
            + " · "
            + (bundle.records[i].evidence.model_id or "Synthetic validation")
        ),
        key=selection,
        on_change=_jump if images else None,
        args=(selection, images),
    )
    if images:
        if images[index] != batch_image:
            st.error("Selection changed. Recheck the image before reviewing.")
            return
        st.markdown(f"**Reviewing {batch_image}** · Linked to Image evidence")
    record = bundle.records[index]
    evidence = record.evidence
    if production := bundle.production.get(evidence.image_id):
        st.markdown("**Production identity at inspection**")
        trace_ui.describe(production)
    score = "Not applicable (synthetic validation)" if evidence.score is None else evidence.score
    flag = "Not defined" if evidence.research_flag is None else str(evidence.research_flag)
    st.write(f"Original score: {score} · Research flag: {flag}")
    st.caption(
        "Agreement concerns the displayed evidence; it is not a defect label or product acceptance."
    )
    decision, note, saved = _editor(record, widget_prefix, index, bool(images))
    if saved:
        try:
            changed = review.revise(record, decision, note, review.utc_now())
            if images:
                st.session_state[widget_prefix + "drafts"].pop(index, None)
            if changed is record:
                st.caption("No changes to save. The revision count stayed the same.")
            else:
                records = bundle.records[:index] + (changed,) + bundle.records[index + 1 :]
                bundle = replace(bundle, records=records)
                st.session_state[prefix + "bundle"] = bundle
                if scope != "demo":
                    activity.record_review()
        except review.ReviewInvalid as exc:
            st.error(str(exc))
    if images:
        drafts = st.session_state[widget_prefix + "drafts"]
        latest = bundle.records[index]
        if (decision, note) != (latest.decision, latest.comment):
            if drafts.get(index) != (decision, note):
                st.warning("Check the note before switching. Invalid text will not be kept.")
            st.button(
                "Discard draft",
                key=widget_prefix + f"discard_{index}",
                on_click=_discard,
                args=(widget_prefix, index, latest),
            )
        if drafts:
            labels = ", ".join(images[i] for i in sorted(drafts))
            st.info(f"Unsaved drafts · {labels}. Save before clearing or leaving the batch.")
    reviewed = sum(r.decision != review.Decision.NOT_REVIEWED for r in bundle.records)
    st.write(f"Reviewed: {reviewed} · Pending: {len(bundle.records) - reviewed}")
    _queue(bundle.records, index, widget_prefix, images)
    if scope == "demo" and not any(r.history for r in bundle.records):
        st.info(
            "No saved review yet. Exports include the two pending records: NOT_REVIEWED, "
            "empty notes, null review timestamps and no revision history."
        )
    if scope == "batch" and access.can("export") and not any(r.history for r in bundle.records):
        st.info(
            "No saved review yet. Review exports include pending records with empty notes, "
            "null timestamps and no revision history."
        )
    presentation.table(
        [
            {
                "Image": r.evidence.image_id,
                "Model": r.evidence.model_id or "Synthetic",
                "Human observation": r.decision.value,
                "Revision": len(r.history),
                "UTC time": r.reviewed_at_utc or "Not reviewed",
            }
            for r in bundle.records
        ],
        "human-review-" + scope,
    )
    st.caption(
        "Set NOT_REVIEWED with an empty note to return to pending. "
        "Earlier revisions remain until clearing."
    )
    review_timeline(bundle, widget_prefix)
    if scope != "demo":
        if root is not None and (
            not images
            or (decision, note) == (bundle.records[index].decision, bundle.records[index].comment)
        ):
            visual_memory_ui.offer(root, scope, bundle, index, widget_prefix)
        memory_ui.during_review(bundle.records[index], bundle.opened, widget_prefix, bundle.lookup)
    if scope != "demo" and not access.can("export"):
        st.caption("Only supervisors can export inspection reviews.")
        return
    name = ("synthetic-" if scope == "demo" else "") + "human-review-" + evidence.inspection_id
    export = access.download if scope != "demo" else bytes
    columns = st.columns(2)
    columns[0].download_button(
        "Download human review JSON",
        export(review.json_bytes(bundle.records)),
        file_name=name + ".json",
        mime="application/json",
        key=prefix + "json",
        on_click="ignore",
    )
    columns[1].download_button(
        "Download human review CSV",
        export(review.csv_bytes(bundle.records)),
        file_name=name + ".csv",
        mime="text/csv; charset=utf-8",
        key=prefix + "csv",
        on_click="ignore",
    )
