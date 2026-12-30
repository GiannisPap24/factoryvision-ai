"""Explicit local batch workflow. Session state contains one bounded batch only."""

from uuid import uuid4

from factoryvision.app import (
    activity,
    history_ui,
    insights_ui,
    presentation,
    report_ui,
    review_ui,
    trace_ui,
)
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history
from factoryvision.inference.batch import (
    MAX_IMAGES,
    BatchService,
    check_budget,
    identity,
    models,
    prepare,
)
from factoryvision.inference.uploads import InputRejected


def reset():
    review_ui.clear("batch")
    for key in (
        "batch_plan",
        "batch_report",
        "batch_signature",
        "batch_started",
        "batch_attempt",
        "batch_progress",
        "batch_failure",
        "batch_detail",
        "batch_region_filter",
        "batch_exports",
        "batch_archive_view",
    ):
        st.session_state.pop(key, None)


def selection_changed():
    trace_ui.clear("batch")
    st.session_state["batch_ack"] = False


def clear():
    trace_ui.clear("batch")
    reset()
    generation = st.session_state.get("batch_upload_generation", 0)
    st.session_state.pop(f"batch_upload_{generation}", None)
    st.session_state["batch_upload_generation"] = generation + 1
    st.session_state["batch_ack"] = False


def detail(row):
    st.subheader(row.image_id + " · " + row.model_name)
    presentation.result_images(
        {
            "original": row.detail.original,
            "heatmap": row.detail.heatmap,
            "overlay": row.detail.overlay,
            "reconstruction": row.detail.reconstruction,
            "reference": row.detail.reference,
        },
        key="batch",
    )
    st.write(row.interpretation)
    st.caption(row.score_label + " · not a defect probability")
    st.write(
        f"Score: {row.score!r} · Frozen threshold: {row.threshold!r}"
        f" · CPU inference: {row.inference_ms:.2f} ms"
    )
    presentation.legend(row.detail.ceiling)
    st.caption(
        "Display preview: at most 384 pixels per side. Full-resolution maps "
        "are released after each image."
    )
    with st.expander("Verified artifact identity"):
        st.code(row.artifact_sha256, language=None)


def _choose_evidence(good, locations):
    choices = list(good)
    key = "batch_detail"
    filter_cleared = False
    # Review can navigate the entire batch, even when evidence is filtered.
    jump = st.session_state.pop("fv_review_batch_jump", None)
    if locations and len(good) > 1:
        all_inputs = "All scored inputs"
        region = st.session_state.get("batch_region_filter", all_inputs)
        if jump in good and region not in (all_inputs, locations[jump]):
            st.session_state["batch_region_filter"] = all_inputs
            filter_cleared = True
        selected = st.selectbox(
            "Filter by frame region",
            [all_inputs, *sorted(set(locations.values()))],
            key="batch_region_filter",
        )
        if selected != all_inputs:
            choices = [label for label in good if locations[label] == selected]
            # Include the options in the widget identity. A shared key can leave
            # the previous image label visible in the browser after filtering.
            key = "fv_review_batch_region_" + "_".join(choices)
            st.caption(
                f"Showing {len(choices)} of {len(good)} scored inputs. "
                "Review follows the selected image. Totals and exports stay unchanged."
            )
    previous = st.session_state.get("fv_review_batch_current")
    if jump in choices:
        st.session_state[key] = jump
    elif key not in st.session_state and previous in choices:
        st.session_state[key] = previous
    return st.selectbox("Inspect individual result", choices, key=key), filter_cleared


def results(report, *, root=None):
    st.warning(
        ("Session only — export before leaving. " if access.can("export") else "Session only. ")
        + "Batch Inspection and Reports retain this batch "
        "and saved reviews. Leaving this pair, changing category or clearing removes them. "
        "Refresh, session expiry or a server restart may also lose them."
    )
    summary, evidence, human = st.tabs(
        [
            "Summary & exports" if access.can("export") else "Summary",
            "Image evidence",
            "Human review",
        ]
    )
    with summary:
        valid = report_ui.render(report)
    if not valid:
        review_ui.clear("batch")
        st.error(
            "Batch evidence and Human Review unavailable: "
            "report validation failed. Clear and retry."
        )
        return
    good = {row.image_id: row for row in report.rows if row.status == "inspected"}
    with summary:
        locations = insights_ui.batch_regions(report)
    chosen = None
    filter_cleared = False
    with evidence:
        if good:
            chosen, filter_cleared = _choose_evidence(good, locations)
            st.caption(f"Linked to Human review · {chosen}")
            detail(good[chosen])
        else:
            st.info("No successful inspection. Rejected, failed and skipped inputs have no maps.")
    with human:
        if filter_cleared:
            st.info("Region filter cleared to show the image selected for review.")
        st.caption(
            "Review successful predictions only. Human observations are separate from the "
            "research report."
            + (
                " Export both if you need results and review history."
                if access.can("export")
                else ""
            )
        )
        review_ui.render("batch", report, root=root, batch_image=chosen)


def render(category, cashew, metal, feature):
    category = "cashew" if category == "Cashew" else "metalparts"
    engine = BatchService(cashew, metal, feature)
    names = {k: cashew.specs[k]["name"] for k in models("cashew")}
    names.update(
        metalparts_autoencoder="Autoencoder",
        metalparts_feature_memory="Feature memory",
    )
    if st.session_state.get("batch_archive_view") and "batch_report" in st.session_state:
        st.info(
            "Batch snapshot retained. Open Reports to review its status or export; "
            "inference will not repeat."
            if access.can("export")
            else "Batch snapshot retained. Review it in Reports without repeating inference."
        )
        st.button(
            "Open quality report",
            on_click=presentation.navigate,
            args=("Reports",),
            disabled=presentation.navigation_locked(),
        )
        if st.button("Clear batch"):
            clear()
            st.rerun()
        results(st.session_state["batch_report"], root=cashew.root)
        return
    layout = st.container(horizontal=True, key="fv-batch-layout", gap="medium")
    setup = layout.container(border=True, key="fv-batch-setup", gap="small")
    inputs = layout.container(border=True, key="fv-batch-inputs", gap="small")
    with setup:
        st.subheader("Batch setup")
        selected = st.selectbox(
            "Batch model", models(category), format_func=names.get, key=f"batch_model_{category}"
        )
        limit = st.number_input(
            "Batch image limit", min_value=1, max_value=MAX_IMAGES, value=20, step=1
        )
        status = engine.status(category, selected)
        if not status["available"]:
            st.info(
                "Selected model unavailable. Preview and validation remain available; "
                "inference requires its original verified local artifacts."
            )
        else:
            st.caption("Selected model artifacts verified; execution still requires permission.")
        uploads = st.file_uploader(
            "Choose batch images",
            type=["png", "jpg", "jpeg"],
            accept_multiple_files=True,
            on_change=selection_changed,
            max_upload_size=8,
            key=f"batch_upload_{st.session_state.get('batch_upload_generation', 0)}",
        )
        if "batch_budget_error" in st.session_state:
            st.error(st.session_state.pop("batch_budget_error"))
        try:
            check_budget([u.size for u in uploads], int(limit))
        except InputRejected as exc:
            clear()
            st.session_state["batch_budget_error"] = str(exc) + " Upload selection cleared."
            st.rerun()
        payloads = tuple(upload.getvalue() for upload in uploads)
        batch_id = identity(category, selected, payloads, int(limit))
        old_plan = st.session_state.get("batch_plan")
        if (
            old_plan is not None
            and old_plan.batch_id != batch_id
            and tuple(item.payload for item in old_plan.items) != payloads
        ):
            selection_changed()
        acknowledged = st.checkbox(
            "I confirm these are permitted images for the selected category, "
            "not official test images.",
            key="batch_ack",
        )
        signature = (batch_id, acknowledged)
        if st.session_state.get("batch_started") and "batch_report" not in st.session_state:
            reference = st.session_state.get("batch_attempt", "unavailable")
            completed = st.session_state.get("batch_progress", 0)
            reason = st.session_state.get("batch_failure", "INTERRUPTED")
            st.error(
                f"The previous run did not complete. {reason} · Run {reference} · "
                f"{completed} {'row' if completed == 1 else 'rows'} confirmed. "
                "Clear before trying again. No automatic resume."
            )
            st.button("Run batch inspection", disabled=True, type="primary", width="stretch")
            st.button("Clear batch", on_click=clear)
            return
        if st.session_state.get("batch_signature") != signature:
            reset()
            if old_plan is not None and old_plan.batch_id == batch_id:
                # A permission toggle invalidates outputs, but the validated input is unchanged.
                st.session_state["batch_plan"] = old_plan
            st.session_state["batch_signature"] = signature
        if "batch_plan" not in st.session_state:
            try:
                st.session_state["batch_plan"] = prepare(category, selected, payloads, int(limit))
            except (MemoryError, RuntimeError):
                st.error(
                    "Batch preview could not finish. Clear the batch and choose smaller images."
                )
                st.button("Clear batch", on_click=clear)
                return
        plan = st.session_state["batch_plan"]
        with inputs:
            st.subheader("Input status")
            for column, label, value in zip(
                st.columns(3),
                ("Selected", "Validated inputs", "Rejected inputs"),
                (len(plan.items), plan.accepted, len(plan.items) - plan.accepted),
                strict=True,
            ):
                column.metric(label, value)
            if not plan.items:
                st.info("No images selected. Add permitted JPEG/PNG files in Batch setup.")
                st.caption(
                    "Validated previews and per-image input checks appear here. "
                    "Validation does not run a model or establish product quality."
                )
            if plan.items:
                with st.expander("Selected batch preview", expanded=True):
                    presentation.table(
                        [
                            {"Image": i.image_id, "Validation": i.error or "Accepted"}
                            for i in plan.items
                        ],
                        "batch-inputs",
                    )
                    with st.container(horizontal=True, key="fv-batch-thumbnails", gap="small"):
                        for item in plan.items:
                            if item.preview:
                                with st.container(key="fv-thumbnail-" + item.image_id):
                                    presentation.image_view(
                                        item.preview,
                                        caption=item.image_id,
                                        width="stretch",
                                        alt=f"{item.image_id} validated input preview",
                                        key="batch-preview-" + item.image_id,
                                        action="Enlarge " + item.image_id,
                                    )
        started = st.session_state.get("batch_started") == batch_id
        production = {}
        if not started:
            images = tuple(item.image_id for item in plan.items if not item.error)
            production = trace_ui.capture("batch", images, saving=history_ui.saving())
        if (
            st.button(
                "Run batch inspection",
                type="primary",
                width="stretch",
                disabled=production is None
                or not (plan.accepted and acknowledged and status["available"])
                or started,
            )
            and not started
        ):
            st.session_state["batch_started"] = batch_id
            st.session_state["batch_attempt"] = uuid4().hex[:12]
            st.session_state["batch_progress"] = 0
            progress = st.progress(0, text="Starting sequential CPU inspection…")

            def update(done, total, state):
                st.session_state["batch_progress"] = done
                progress.progress(done / total, text=f"{done}/{total} · {state}")

            try:
                report = engine.run(plan, update)
                access.recheck(cashew.root)
                # Publish one complete immutable report, never a partially mutated result list.
                st.session_state["batch_report"] = report
                activity.record_inspection(
                    (row for row in report.rows if row.status == "inspected"), batch=True
                )
                history_ui.publish(
                    cashew.root, inspection_history.from_batch, report, production=production
                )
                st.rerun()
            except access.Denied:
                raise
            except Exception as exc:
                # Store only fixed diagnostics. Backend exception text can contain private paths.
                st.session_state["batch_failure"] = (
                    "MEMORY_LIMIT"
                    if isinstance(exc, MemoryError)
                    else "INPUT_CHANGED"
                    if isinstance(exc, InputRejected)
                    else "EXECUTION_ERROR"
                )
                # Render the terminal controls from the existing no-replay guard immediately.
                st.rerun()
        st.button("Clear batch", on_click=clear)
        if not status["available"]:
            presentation.setup_help()
        with st.expander("Permitted inputs and processing limits"):
            st.warning(
                "Research demonstration only. No industrial acceptance/rejection decisions. "
                "Use permitted category-matched images; official test images and transformed "
                "copies are prohibited. MetalParts has no validated binary threshold."
            )
            st.caption(
                "One model · Sequential CPU · JPEG/PNG · 8 MiB per image · 32 MiB total · "
                "4096 pixels per side / 16M pixels per image. "
                "MetalParts minimum: 256 pixels per side. "
                "Uploader order is preserved; filenames are not included in results."
            )
    if "batch_report" in st.session_state:
        st.button(
            "Open quality report",
            on_click=presentation.navigate,
            args=("Reports",),
            disabled=presentation.navigation_locked(),
        )
        results(st.session_state["batch_report"], root=cashew.root)
    st.caption(
        "No background jobs, cancellation or resumption. A completed batch is not rerun "
        "on reruns. Clear images/results when finished; no secure memory erasure is claimed."
    )
