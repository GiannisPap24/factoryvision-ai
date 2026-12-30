"""Optional operator history. Only explicit, successful run actions can append."""

import hashlib
import re
from datetime import UTC, datetime, timedelta

from factoryvision.app import memory_ui, trace_ui
from factoryvision.app.localized import st
from factoryvision.inference import history_export, history_summary
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference.reporting import model_info

CATEGORIES = {"cashew": "Cashew", "metalparts": "MetalParts"}
PERIODS = {
    None: "All time",
    7: "Last 7 days",
    30: "Last 30 days",
    90: "Last 90 days",
    "custom": "Custom dates",
}
ISSUES = {
    None: "All outcomes",
    "incomplete": "Any rejected, failed or skipped",
    "rejected": "Rejected inputs",
    "failed": "Failed inspections",
    "skipped": "Skipped inputs",
}


def saving():
    return st.session_state.get("fv_history_mode") == "save"


def _mode(mode):
    st.session_state["fv_history_mode"] = mode
    st.session_state.pop("fv_history_message", None)
    st.session_state.pop("fv_history_offset", None)


def publish(root, project, *args, production=None, **kwargs):
    """Call only from an explicit run event, never from result rendering."""
    # Bind the time boundary before a possible append, including a write that
    # succeeds but cannot be confirmed. The review consumes this once per source.
    scope = "batch" if project is history.from_batch else "single"
    # Freeze assignments to the published source. Only scored batch inputs survive.
    if production and scope == "batch":
        production = {
            row.image_id: production[row.image_id]
            for row in args[0].rows
            if row.status == "inspected"
        }
    st.session_state[f"fv_review_{scope}_production"] = dict(production or {})
    key = f"fv_review_{scope}_lookup"
    st.session_state.pop(key, None)
    if st.session_state.get("fv_history_mode") in ("read", "save"):
        before = datetime.now(UTC).isoformat(timespec="microseconds")
        st.session_state[key] = memory_ui.Lookup(root, before)
    if not saving():
        return
    try:
        run = project(*args, **kwargs)
        if run is None:
            return
        st.session_state[key] = memory_ui.Lookup(root, run.recorded, run.run_id)
        if production:
            history.append(root, run, production=production)
        else:
            history.append(root, run)
    except access.Denied:
        raise
    except Exception:
        # Recording must never invalidate a successful result or invite another inference.
        _mode("read")
        st.session_state["fv_history_message"] = (
            "History write unconfirmed. Saving paused. Check Reports before continuing. "
            "The inspection was not repeated."
        )


def status():
    warning = st.session_state.get("fv_history_message")
    if warning:
        st.warning(warning)
    if saving():
        st.caption("Local history on for both categories.")


def run_control():
    """Allow pausing in place without navigating away from an upload."""
    if saving() or st.session_state.get("fv_history_message"):
        slot = st.empty()
        if saving():
            slot.button("History on · Pause saving", on_click=_mode, args=("read",))
        return slot
    return None


def overview(root):
    """Keep the saved week separate from today's in-memory session totals."""
    status()
    if st.session_state.get("fv_history_mode", "closed") == "closed":
        st.caption("Saving is off. Open history to see saved runs or enable saving.")
        return
    try:
        days = history.week(root)
    except history.HistoryError:
        st.warning("Saved activity unavailable. Check local storage in Reports.")
        return
    total = sum(d.runs for d in days)
    if not total:
        st.caption("No runs saved in the last 7 days (UTC).")
        return
    inputs = sum(d.inputs for d in days)
    peak = max(d.inputs for d in days)
    runs_label = "run" if total == 1 else "runs"
    inputs_label = "input" if inputs == 1 else "inputs"
    st.caption(
        f"Last 7 days (UTC) · {total:,} saved {runs_label} · {inputs:,} {inputs_label} scored"
    )
    bars = "".join(
        f"<li><span>{d.inputs:,}</span>"
        f'<i aria-hidden="true" style="height:{56 * d.inputs / peak:.2f}px"></i>'
        f'<time datetime="{d.day}" title="{d.day}">{d.day:%d}</time></li>'
        for d in days
    )
    st.html(
        '<ol class="fv-week" aria-label="Inputs scored by UTC day of month, both categories">'
        f"{bars}</ol>"
    )


def _offset(index):
    st.session_state["fv_history_offset"] = index


def _short_ids(runs):
    prefixes = [run.run_id[:8] for run in runs]
    return {r.run_id: r.run_id[:8] if prefixes.count(r.run_id[:8]) == 1 else r.run_id for r in runs}


def _describe(run, labels):
    return f"{labels[run.run_id]} · {run.recorded[:19].replace('T', ' ')} UTC"


def _pair(selected, other):
    st.caption(
        "Selected run first. Times are means per method result. Different input mixes "
        "can affect timing. Flag counts refer to frozen research thresholds."
    )
    rows = []
    for model, pair in history_summary.compare(selected, other).items():
        name = model_info(selected.category, model).name
        for label, item in zip(("Selected", "Other"), pair, strict=True):
            rows.append(
                {
                    "Run": label,
                    "Method": name,
                    "Results": item.count,
                    "Above threshold": "Unavailable" if item.above is None else str(item.above),
                    "Mean (ms)": f"{item.mean_ms:,.2f}",
                }
            )
    with st.container(key="fv-table-history-methods"):
        st.table(rows)
    if selected.workflow == "Batch":
        with st.container(key="fv-table-history-outcomes"):
            st.table(
                [
                    {
                        "Batch": label,
                        "Scored": r.inputs,
                        "Rejected": r.rejected,
                        "Failed": r.failed,
                        "Skipped": r.skipped,
                    }
                    for label, r in (("Selected", selected), ("Other", other))
                ]
            )
    st.caption(
        "Run-local input numbers do not identify the same physical items across runs. "
        "These counts cannot establish a change in defect rate."
    )


def _follow_up(root, page, run):
    if page.count < 2:
        return
    with st.expander("Compare saved runs"):
        if page.count > history.EXPORT_LIMIT:
            st.caption(f"Filter to {history.EXPORT_LIMIT} runs or fewer to compare all matches.")
            return
        scope = hashlib.sha256(repr((page.snapshot, page.filters)).encode()).hexdigest()
        if not st.toggle(
            "Summarize all matching runs",
            key=f"history-summary-{scope}",
            help="Include every page. Changing filters or saved runs resets the summary.",
        ):
            return
        runs = history.view_selection(root, page)
        total = history_summary.workload(runs)
        st.caption(
            f"{total.runs} matching runs · {total.inputs} inputs scored · "
            f"{total.results} model results"
        )
        st.caption(
            f"Incomplete batches · {total.incomplete} · Inputs rejected {total.rejected}, "
            f"failed {total.failed}, skipped {total.skipped}"
        )
        others = {r.run_id: r for r in runs if history_summary.compatible(run, r)}
        st.caption(
            "Comparison requires the same category, workflow, models, artifacts and thresholds."
        )
        if not others:
            st.info("No other compatible run in this selection.")
            return
        labels = _short_ids(runs)
        st.markdown(f"**Selected** · {_describe(run, labels)}")
        choice = st.selectbox(
            "Compare against",
            list(others),
            index=None,
            format_func=lambda key: _describe(others[key], labels),
            key=f"history-other-{scope}-{run.run_id}",
        )
        if choice is not None:
            _pair(run, others[choice])


def _details(run):
    st.caption(
        f"{CATEGORIES[run.category]} · {run.workflow} · {run.recorded[:19].replace('T', ' ')} UTC"
    )
    methods = {m.model_id: model_info(run.category, m.model_id) for m in run.measurements}
    if run.workflow == "Batch":
        st.caption(
            f"{run.inputs} inspected · {run.rejected} rejected · {run.failed} failed · "
            f"{run.skipped} skipped"
        )
    with st.container(key="fv-table-history-details"):
        st.table(
            [
                {
                    "Input": item.image_id,
                    "Method": methods[item.model_id].name,
                    "Score": str(item.score),
                    "Threshold": "Unavailable" if item.threshold is None else str(item.threshold),
                    "Research flag": "Unavailable"
                    if item.flag is None
                    else ("Above" if item.flag else "At or below"),
                    "Inference (ms)": str(item.inference_ms),
                }
                for item in run.measurements
            ]
        )
    st.caption(
        "Research readings only. Scores use method-specific scales. "
        "Flags describe frozen thresholds and cannot establish product quality."
    )
    with st.expander("Run and model identity", type="compact"):
        st.text(f"Run ID · {run.run_id}")
        for method in methods.values():
            st.text(f"{method.name} · SHA-256 {method.registered_artifact_sha256}")


def _deletion(root, page, run, *, unfiltered):
    with st.expander("Delete saved history", type="compact"):
        st.caption(
            "Deletion is permanent in this workspace. Current session results stay available."
        )
        size, revision = page.snapshot
        options = ["Selected run"]
        if unfiltered and size > 1:
            options.append(f"All {size} runs")
        scope = st.radio("Delete from local history", options, horizontal=True)
        target = run.run_id if scope == options[0] else None
        label = (
            f"Delete run {_short_ids(page.runs)[target]}" if target else f"Delete all {size} runs"
        )
        # Bind both actions to the selection and observed revision, including concurrent sessions.
        token = f"{size}-{revision}-{target}"
        confirmed = st.checkbox(f"I confirm permanent deletion · {label}", key="ack-" + token)
        if st.button(label, disabled=not confirmed, key="remove-" + token):
            history.remove(root, snapshot=page.snapshot, run_id=target)
            _offset(0)
            st.session_state["fv_history_deleted"] = True
            st.rerun()


def _export(root, page, run):
    with st.expander("Export saved runs"):
        options = [f"Selected run · {_short_ids(page.runs)[run.run_id]}"]
        if 1 < page.count <= history.EXPORT_LIMIT:
            options.append(f"All {page.count} matching runs")
        scope = st.radio("History export scope", options, horizontal=True)
        if page.count > history.EXPORT_LIMIT:
            st.caption(
                f"Narrow the filters to {history.EXPORT_LIMIT} runs or fewer for a group export."
            )
        st.caption(
            "Files include run IDs, UTC times, counts and model readings. "
            "They exclude images, filenames and review notes. Keep downloads private."
        )
        target = run.run_id if scope == options[0] else None
        # A stale click cannot prepare a new filter scope after concurrent changes.
        selection = (page.snapshot, page.filters, target)
        key = hashlib.sha256(repr(selection).encode()).hexdigest()
        if st.button("Prepare history files", key=f"prepare-{key}"):
            files = history_export.build(root, page, target)
            st.caption(
                f"{files.runs} {'run' if files.runs == 1 else 'runs'} · "
                f"{files.results} model {'result' if files.results == 1 else 'results'}. "
                "CSV repeats run counts for each result. JSON groups results by run."
            )
            with st.container(horizontal=True, gap="small"):
                for kind, data, mime in (
                    ("CSV", files.csv_bytes, "text/csv"),
                    ("JSON", files.json_bytes, "application/json"),
                ):
                    st.download_button(
                        f"Download history {kind}",
                        access.download(data),
                        file_name=f"inspection-history.{kind.lower()}",
                        mime=mime,
                        on_click="ignore",
                        icon=":material/download:",
                    )


def _list(root):
    a, b, c = st.columns(3)
    common = {"on_change": _offset, "args": (0,)}
    category = a.selectbox(
        "Saved category",
        [None, *history.CATEGORIES],
        format_func=lambda key: CATEGORIES.get(key, "Both categories"),
        **common,
    )
    workflow = b.selectbox(
        "Workflow",
        [None, *history.WORKFLOWS],
        format_func=lambda key: key or "All workflows",
        **common,
    )
    days = c.selectbox("Period", list(PERIODS), format_func=PERIODS.get, **common)
    dates = None
    if days == "custom":
        today = datetime.now(UTC).date()
        dates = st.date_input(
            "Saved dates (UTC)",
            (today - timedelta(days=6), today),
            max_value=today,
            format="YYYY-MM-DD",
            **common,
        )
        if len(dates) != 2:
            st.info("Select both dates to include the first and last day.")
            return
        days = None
    with st.expander("Find a run or filter batch outcomes", type="compact"):
        left, right = st.columns(2)
        prefix = (
            left.text_input(
                "Run ID starts with", max_chars=32, placeholder="4–32 characters", **common
            )
            .strip()
            .lower()
        )
        issue = right.selectbox("Batch follow-up", list(ISSUES), format_func=ISSUES.get, **common)
        st.caption(
            "Batch follow-up uses processing outcomes only. "
            "History includes batches with at least one scored input."
        )
    if prefix and not re.fullmatch(r"[a-f0-9]{4,32}", prefix):
        st.warning("Use 4–32 hexadecimal characters from the run ID.")
        return
    if issue and workflow not in (None, "Batch"):
        st.info("Select Batch or All workflows to use the batch follow-up filter.")
        return
    if prefix or issue:
        st.caption(
            " · ".join(
                part
                for part in (
                    f"Run ID starts with {prefix}" if prefix else "",
                    f"Batch follow-up · {ISSUES[issue]}" if issue else "",
                )
                if part
            )
        )
    page = history.browse(
        root,
        prefix=prefix,
        issue=issue,
        dates=dates,
        category=category,
        workflow=workflow,
        days=days,
        page=st.session_state.get("fv_history_offset", 0),
    )
    if st.session_state.pop("fv_history_deleted", False):
        st.success("Deletion complete. Active session results were left unchanged.")
    if page.snapshot is None:
        st.info("No saved inspections yet. Previews and Demo never create history.")
        return
    if not page.runs:
        st.info("No saved runs match these filters.")
        return
    st.html(
        '<section class="fv-activity" aria-label="Filtered history"><dl>'
        f"<div><dt>Saved runs</dt><dd>{page.count:,}</dd></div>"
        f"<div><dt>Inputs scored</dt><dd>{page.inputs:,}</dd></div>"
        f"<div><dt>Mean inference</dt><dd>{page.mean_ms:,.2f} ms</dd></div>"
        f"<div><dt>Page</dt><dd>{page.index + 1} / "
        f"{(page.count + history.PAGE_SIZE - 1) // history.PAGE_SIZE}</dd></div></dl></section>"
    )
    labels = _short_ids(page.runs)
    with st.container(key="fv-table-saved-history"):
        st.table(
            [
                {
                    "Run": labels[run.run_id],
                    "Saved (UTC)": run.recorded[:19].replace("T", " "),
                    "Category": CATEGORIES[run.category],
                    "Workflow": run.workflow,
                    "Inputs": run.inputs,
                    "Results": len(run.measurements),
                    "Rejected / failed / skipped": f"{run.rejected} / {run.failed} / {run.skipped}"
                    if run.workflow == "Batch"
                    else "—",
                }
                for run in page.runs
            ]
        )
    if page.count > history.PAGE_SIZE:
        with st.container(horizontal=True):
            st.button(
                "Newer runs", disabled=page.index == 0, on_click=_offset, args=(page.index - 1,)
            )
            st.button(
                "Older runs",
                disabled=(page.index + 1) * history.PAGE_SIZE >= page.count,
                on_click=_offset,
                args=(page.index + 1,),
            )
    by_id = {run.run_id: run for run in page.runs}
    selected = st.selectbox(
        "Run details", list(by_id), format_func=lambda key: _describe(by_id[key], labels)
    )
    run = by_id[selected]
    _details(run)
    for image, link in history.production_links(root, run).items():
        st.caption(image)
        trace_ui.saved(link)
    memory_ui.saved(root, page, run)
    _follow_up(root, page, run)
    if access.can("export"):
        _export(root, page, run)
    if access.can("delete"):
        _deletion(root, page, run, unfiltered=page.filters == history.Filters())


def render(root):
    mode = st.session_state.get("fv_history_mode", "closed")
    with st.container(border=True, key="fv-card-history", gap="small"):
        st.subheader("Inspection history")
        st.caption(
            "Optional local history keeps run metadata, scores and timings until you delete "
            "them. No images, filenames or notes."
            if access.can("delete")
            else "Only supervisors can export or delete saved runs. No images, filenames or notes."
        )
        if mode == "closed":
            st.button(
                "Open local history", on_click=_mode, args=("read",), icon=":material/history:"
            )
            return
        status()
        with st.container(horizontal=True, gap="small"):
            if saving():
                st.button("Pause saving", on_click=_mode, args=("read",))
            elif access.can("record"):
                st.button(
                    "Enable saving this session", on_click=_mode, args=("save",), type="primary"
                )
            st.button("Close history", on_click=_mode, args=("closed",))
            st.button("Refresh history", on_click=_offset, args=(0,))
        if access.can("record"):
            st.caption(
                "Saving covers future Inspect, Compare and Batch runs in both categories. "
                "Closing history stops saving. Dates use UTC. Mean time is per model result."
            )
        try:
            _list(root)
        except history.HistoryError:
            st.error(
                "History unavailable or changed. Refresh and verify local storage. "
                "Existing files have not been replaced."
            )
