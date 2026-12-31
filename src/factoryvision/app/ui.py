"""Local inspection interface. All scoring lives in factoryvision.inference."""

from pathlib import Path

import torch

from factoryvision.app import (
    activity,
    batch_ui,
    blind_ui,
    catalog_ui,
    dashboard_ui,
    dataset_ui,
    demo_ui,
    history_ui,
    insights_ui,
    inspection_login,
    language,
    lot_recurrence_ui,
    manual_ui,
    memory_ui,
    metalparts_ui,
    physical_testing_ui,
    presentation,
    probe_ui,
    review_ui,
    root_cause_ui,
    station_center,
    surface_analytics_ui,
    trace_ui,
    virtual_lab_ui,
    visual_memory_ui,
)
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history
from factoryvision.inference.batch import BatchService
from factoryvision.inference.service import InspectionService, ModelUnavailable
from factoryvision.inference.uploads import InputRejected, decode_upload
from factoryvision.inference.visualization import panels


@st.cache_resource(max_entries=1, show_spinner=False)
def service():
    torch.set_num_threads(4)
    return InspectionService(Path.cwd())


def research():
    st.subheader("Recorded Cashew evidence")
    with st.container(border=True, key="fv-card-research-status", gap="small"):
        st.markdown("**HISTORICAL · Official test now observed**")
        st.write(
            "One frozen evaluation · Milestone 2B · Model card dated 24 October 2026. "
            "150 images: 100 anomalous and 50 normal. These are recorded results, "
            "not a new evaluation or evidence of production readiness."
        )
        st.warning(
            "Autoencoder missed 48 of 100 anomalies; spatial mean missed 85. "
            "Zero observed false positives for spatial mean does not establish zero risk."
        )
    with st.container(border=True, key="fv-card-research-ranking", gap="small"):
        st.subheader("Ranking and localization")
        st.caption("Published precision · AUROC and AP are not accuracy or defect probabilities.")
        presentation.table(
            {
                "Metric": ["Image AUROC", "Image AP", "Pixel AUROC", "Pixel AP"],
                "Autoencoder": ["0.937600", "0.943219", "0.818119", "0.080936"],
                "Spatial mean": ["0.736800", "0.841216", "0.895301", "0.267302"],
            },
            "research-cashew-ranking",
        )
        st.write(
            "The autoencoder ranks images better on this test; spatial mean ranks pixels "
            "better. Good image ranking does not imply precise defect localization or "
            "overall neural-model superiority."
        )
        with st.expander("How to read these metrics"):
            st.write(
                "AUROC measures ranking across thresholds. AP is non-interpolated average "
                "precision, not trapezoidal PR area. Image prevalence is 66.7% anomalous; "
                "AP and precision do not transfer directly to a low-defect production line."
            )
            st.write(
                "Pixel metrics pool 2,457,600 resized pixels, including normal images, "
                "with 27,672 positives. Correlated pixels and background imbalance limit "
                "interpretation. No AUPRO or thresholded pixel metrics are claimed."
            )
    with st.container(border=True, key="fv-card-research-threshold", gap="small"):
        st.subheader("Outcomes at frozen thresholds")
        presentation.table(
            {
                "Metric": [
                    "TN / FP / FN / TP",
                    "Precision",
                    "Recall",
                    "F1",
                    "Normal false-positive rate",
                ],
                "Autoencoder": ["47 / 3 / 48 / 52", "0.945455", "0.520000", "0.670968", "0.060000"],
                "Spatial mean": [
                    "50 / 0 / 85 / 15",
                    "1.000000",
                    "0.150000",
                    "0.260870",
                    "0.000000",
                ],
            },
            "research-cashew-threshold",
        )
        st.caption(
            "TN: true negative · FP: false positive · FN: false negative · TP: true positive. "
            "Observed false positives: 3 versus 0 among 50 normals."
        )
        with st.expander("Exact thresholds and methodology"):
            st.write("Autoencoder: **0.0031531278509646654**")
            st.write("Spatial mean: **0.017185416119173163**")
            st.write(
                "315 normal fitting images; 67 normal validation images; 68 separate normal "
                "calibration images. Linear 95th percentile; strict score > threshold. "
                "These empirical thresholds do not guarantee a production false-alarm rate."
            )
            st.write(
                "Both methods use 128 × 128 RGB with bilinear antialiased resizing and "
                "raw mean squared RGB residuals. Masks use nearest-neighbor resizing. "
                "Identical test membership; protocol, artifacts and thresholds frozen before "
                "prediction. No test-driven postprocessing, retraining or recalibration."
            )
    with st.expander("Uncertainty and study limitations", expanded=True):
        st.write(
            "One category, one seed and one observed test set. Physical-item and acquisition "
            "independence is not established; near-duplicate uncertainty remains. Square "
            "resizing may hide small defects; residuals can emphasize edges and background. "
            "No camera, factory-shift or industrial-readiness validation is established."
        )
        st.caption(
            "AE-minus-mean image AUROC difference: 0.2008 (conditional paired-bootstrap "
            "95% interval 0.110195 to 0.291805); AP difference: 0.102003 "
            "(0.032783 to 0.167381). The 1,000 image-stratified resamples assume image "
            "independence; physical-item/acquisition independence is unverified."
        )
    st.subheader("Development evidence and evaluation gates")
    st.info(
        "DEVELOPMENT ONLY · Feature-memory and student–teacher: official Cashew defect "
        "metrics are not established. Artificial-probe diagnostics do not establish "
        "real-defect accuracy and cannot be compared with the official-test results above."
    )
    st.warning(
        "PCB1: BLOCKED — confirmed source overlap. PCB2: INCONCLUSIVE — "
        "56 similarity pairs remain unresolved; no independent human adjudication."
    )
    with st.expander("Sources and historical provenance"):
        st.write(
            "Packaged authority: model_cards/model-card.md (Milestone 2B). "
            "Source-distribution counterpart: docs/model-card.md. Historical run reference: "
            "runs/cashew-eval-v1/metrics.json; research assets are not included in this package."
        )
        st.caption(
            "Historical Cashew runtime: Python 3.12.15, torch 2.13.0+cpu, Windows AMD64. "
            "This provenance is separate from the current application runtime."
        )
        st.write(
            "Development sources: model_cards/feature-model-card.md and "
            "model_cards/student-model-card.md. Open Model Catalog for frozen artifact "
            "identities, model cards and the verified evidence index."
        )


def show_result(result, display=None):
    view = panels(result)
    with st.container(border=True, key="fv-card-result-" + result.model_id):
        st.subheader(result.model_name)
        from factoryvision.inference.model_catalog import METHODS

        st.caption(METHODS[result.model_id][0])
        presentation.result_images(view, display, key=result.model_id)
        presentation.legend(view["ceiling"])
        presentation.diagnostics(
            (
                ("Anomaly score", f"{result.score:.8f}"),
                (
                    "Frozen threshold",
                    "Unavailable" if result.threshold is None else f"{result.threshold:.8f}",
                ),
                ("CPU inference", f"{result.inference_ms:.1f} ms"),
            ),
            result.model_id,
        )
        st.caption(result.score_label + " · scores are not probabilities")
        if result.above_threshold is None:
            st.warning("No valid frozen threshold: no binary decision is available.")
        elif result.above_threshold:
            st.warning("Above frozen threshold — elevated anomaly score; inspect the output.")
        else:
            st.info("At or below frozen threshold — this does not establish defect absence.")
        with st.expander("Score precision, timing and model identity"):
            st.write(f"Raw score: {result.score!r} · threshold: {result.threshold!r}")
            st.caption(
                f"Preprocess {result.preprocessing_ms:.1f} ms · artifact verification/loading "
                f"{result.artifact_check_load_ms:.1f} ms · total {result.total_ms:.1f} ms"
            )
            st.code(result.artifact_sha256, language=None)


def _research_reports(root):
    dataset_ui.reports(root)
    source = st.session_state.get("batch_report")
    if source is None:
        with st.container(border=True, key="fv-card-report-empty", gap="small"):
            st.subheader("Evidence starts with a completed batch")
            st.info(
                "A research report requires a batch run with a verified local model. "
                "You can still preview images without one, "
                "but inference is disabled."
            )
            with st.container(horizontal=True):
                st.button(
                    "Open Batch Inspection",
                    type="primary",
                    disabled=presentation.navigation_locked(),
                    on_click=presentation.navigate,
                    args=("Batch inspection",),
                )
                st.button(
                    "Check models in Catalog",
                    disabled=presentation.navigation_locked(),
                    on_click=presentation.navigate,
                    args=("Model Catalog",),
                )
            st.caption(
                "Reports are session-local. Synthetic Demo has its own validation exports; "
                "it does not create a research report."
            )
    else:
        batch_ui.results(source, root=root)
        st.button("Clear report and batch", on_click=batch_ui.clear)


def _daily_reports(root):
    # Keep the selected queue first during follow-up reruns, including on mobile.
    focus = st.session_state.get("fv_reports_focus")
    if focus == "manual":
        manual_ui.reports(root)
    if focus == "visual":
        visual_memory_ui.reports(root)
    trace_ui.reports(root)
    history_ui.render(root)
    if focus != "manual":
        manual_ui.reports(root)
    memory_ui.reports()
    if focus != "visual":
        visual_memory_ui.reports(root)


def _section_changed():
    st.session_state.pop("fv_reports_focus", None)


def _reports(root):
    dashboard_ui.destination(root)
    with st.container(key="fv-report-sections", gap="xsmall"):
        area = st.radio(
            "Report section",
            ["All", "Daily work", "Statistics", "Research"],
            horizontal=True,
            key="fv_reports_area",
            on_change=_section_changed,
            disabled=presentation.navigation_locked(),
        )
        st.caption(
            "Leaving a section clears unsaved edits, dataset drafts and registration marks. "
            "Save your work first."
            if access.can("operations")
            else "Leaving a section clears unsaved edits. Save your work first."
        )
    if area in ("All", "Daily work"):
        if not st.session_state.get("fv_reports_focus"):
            st.subheader("Daily work")
        _daily_reports(root)
    if area in ("All", "Statistics"):
        st.subheader("Statistics")
        surface_analytics_ui.reports(root)
        root_cause_ui.reports(root)
        lot_recurrence_ui.reports(root)
        blind_ui.reports(root)
        insights_ui.cost_simulator()
    else:
        lot_recurrence_ui.clear()
    if area in ("All", "Research"):
        st.subheader("Research reports")
        _research_reports(root)
    else:
        dataset_ui.clear()


def inspect(engine, statuses, compare=False):
    if not any(row["available"] for row in statuses):
        st.caption("Inference unavailable · No verified local model artifacts")
    controls, output, preview_slot, tools = presentation.inspection_layout(compare)
    preview = None
    with controls:
        st.subheader("Inspection setup", anchor="inspection-setup")
        available = {s["id"]: s["name"] for s in statuses if s["available"]}
        chosen = st.multiselect(
            "Models",
            options=list(available),
            default=list(available)[:1],
            format_func=available.get,
            max_selections=None if compare else 1,
            key="compare_models" if compare else "inspect_model",
        )
        upload = presentation.inspection_input("Cashew", compare=compare)
        payload, digest, acknowledged = presentation.permitted_input(upload, "Cashew", "cashew_ack")
        identity = (
            digest,
            tuple(chosen),
            compare,
            acknowledged,
        )
        if st.session_state.get("request_identity") != identity:
            st.session_state.pop("results", None)
            st.session_state["request_identity"] = identity
        valid = False
        if payload is not None:
            try:
                preview = decode_upload(payload)
                valid = True
            except InputRejected as exc:
                st.error(str(exc))
        production = trace_ui.capture("single", saving=history_ui.saving()) if valid else {}
        rerun_notice = st.empty()
        if st.button(
            "Run inspection",
            type="primary",
            icon=":material/center_focus_strong:",
            width="stretch",
            disabled=production is None or not (valid and chosen and acknowledged),
        ):
            st.session_state.pop("results", None)
            try:
                with st.spinner("Verifying frozen artifacts and running CPU inference…"):
                    results = engine.inspect_many(payload, chosen)
                    access.recheck(engine.root)
                    st.session_state["results"] = results
                    activity.record_inspection(st.session_state["results"])
                    history_ui.publish(
                        engine.root,
                        inspection_history.from_inspection,
                        "cashew",
                        st.session_state["results"],
                        compare=compare,
                        production=production,
                    )
            except (InputRejected, ModelUnavailable) as exc:
                st.error(str(exc))
            except (RuntimeError, MemoryError) as exc:
                presentation.inference_failure(exc)
        st.button("Clear image and results", on_click=presentation.clear_inspection)
        if compare and st.session_state.get("results"):
            st.markdown("[View comparison results](#comparison-results)")
        if not available:
            st.info(
                "No verified local model artifacts are available. "
                "Preview remains available; inference is disabled. "
                "See Model Catalog for prerequisites."
            )
            presentation.setup_help()
        with st.expander("Permitted inputs and limits"):
            st.write(
                "Cashew research models: category and distribution are not detected "
                "automatically. Official test images, including PCB1/PCB2, are prohibited."
            )
            st.caption(
                "JPEG / PNG · ≤8 MiB · ≤4096 pixels per side · ≤16M pixels · "
                "opaque, upright, single-frame. Uploads stay in process memory."
            )
        st.caption(
            "Models are displayed in selection order. Their raw scores use different scales; "
            "they cannot be used to rank models. Changing the image or selection clears results."
            if compare
            else "Preview only until an explicit run. "
            "Changing image, model or consent clears results."
        )
    results = st.session_state.get("results", ())
    # Fill the pre-Run slot after execution so even the first result warns before another Run.
    if results:
        rerun_notice.warning(review_ui.rerun_message())
    with preview_slot.container():
        if results and not compare:
            show_result(results[0])
        else:
            presentation.input_viewer(
                preview if valid else None,
                compare=compare,
                tools=tools,
                category="cashew",
                model_id=chosen[0] if chosen and chosen[0] in available else None,
            )
    with output:
        if compare:
            if results:
                presentation.comparison_panels(results, show_result)
            else:
                st.info(
                    "No model output yet. Upload a permitted image and explicitly run inspection."
                )
        review_ui.render("single", results or None, "cashew", root=engine.root)


def render(engine, metal_engine=None):
    st.set_page_config(
        page_title="FactoryVision AI · V3",
        page_icon=":material/center_focus_strong:",
        layout="wide",
    )
    presentation.styling()
    try:
        inspection_login.render(engine.root, _workbench, engine, metal_engine)
    finally:
        st.session_state.pop(language.CHANGED, None)


def _overview_actions(role, center, wizard):
    if not wizard:
        station_center.toggle(role, disabled=presentation.navigation_locked())
    if not center:
        physical_testing_ui.toggle(role)


def _workbench(engine, metal_engine):
    role = access.dashboard_role(engine.root)
    if role == "researcher":
        with st.container(key="fv-workbench"), st.container(key="fv-shell", gap="small"):
            presentation.header()
            st.title("Research evidence")
            category = st.selectbox("Evidence category", ["Cashew", "MetalParts"])
            dashboard_ui.research(engine.root, category)
        return
    if role == "reader":
        with st.container(key="fv-workbench"), st.container(key="fv-shell", gap="small"):
            presentation.header()
            st.title("Saved inspections")
            st.caption("Read only · You can browse history, manual cases and visual memory.")
            visual_memory_ui.housekeeping(engine.root)
            manual_ui.housekeeping(engine.root)
            dashboard_ui.station(engine.root, role)
            trace_ui.reports(engine.root)
            history_ui.render(engine.root)
            manual_ui.reports(engine.root)
            visual_memory_ui.reports(engine.root)
        return
    frame = st.container(key="fv-workbench", gap="xxsmall")
    with frame.container(horizontal=True, key="fv-masthead", gap=None):
        presentation.header()
        navigation_notice = st.container(key="fv-session-notice", horizontal=True, gap="xsmall")
        category, page = presentation.navigation()
    content = frame.container(key="fv-shell", gap="small")
    with content:
        visual_memory_ui.housekeeping(engine.root)
        manual_ui.housekeeping(engine.root)
    previous = st.session_state.get("active_page")
    was_lab = st.session_state.get("fv_showing_lab", False)
    launch_lab = st.session_state.pop("fv_lab_request", False)
    if previous != page or st.session_state.get("active_category") != category:
        station_center.clear()
        demo_ui.clear()
        lot_recurrence_ui.clear()
        dataset_ui.clear()
        catalog_ui.center.clear()
    presentation.switch_category(category)
    if previous != page:
        trace_ui.clear("search")
        st.session_state.pop("fv_reports_focus", None)
        if {previous, page} <= {"Batch inspection", "Reports"}:
            if page == "Reports" and "batch_report" in st.session_state:
                st.session_state["batch_archive_view"] = True
        else:
            batch_ui.clear()
            st.session_state.pop("batch_archive_view", None)
        presentation.clear_inspection()
        st.session_state["active_page"] = page
    titles = {
        "Overview": (
            {
                "owner": "Operations dashboard",
                "operator": "Operator dashboard",
                "supervisor": "Supervisor dashboard",
            }[role],
            "Local inspection workspace",
        ),
        "Image inspection": (
            "Inspect",
            "Check the frame before running a model.",
        ),
        "Compare": (
            "Compare models",
            "One input, distinct methods. Compare maps, not raw score scales.",
        ),
        "Batch inspection": (
            "Batch inspection",
            "Validate inputs, run sequential CPU inspection and review every outcome.",
        ),
        "Reports": (
            "Quality reports",
            "Browse saved inspections or export the current batch without rerunning inference."
            if access.can("export")
            else "Browse saved inspections and review the current batch.",
        ),
        "Model Catalog": (
            "Model Catalog",
            "Six frozen methods. Transparent provenance and local availability.",
        ),
        "Research results": (
            "Research evidence",
            "Recorded experiments, methodology and limits. No new evaluation.",
        ),
        "Synthetic demo": (
            "Synthetic Demo",
            "Original geometry. Validation only. No model inference.",
        ),
    }
    manual = page == "Image inspection" and st.session_state.get("manual_mode", False)
    if manual:
        titles[page] = (
            "Inspect",
            "Manual · Select a region and record your observation without AI.",
        )
    diagnostics = page == "Synthetic demo" and probe_ui.opened()
    if diagnostics:
        titles[page] = (
            "Capture diagnostics",
            "Generated checkerboards · No camera or model inference.",
        )
    if (
        launch_lab
        and page == "Synthetic demo"
        and not diagnostics
        and "synthetic_demo" not in st.session_state
    ):
        st.session_state[virtual_lab_ui.OPEN] = True
    lab = page == "Synthetic demo" and st.session_state.get(virtual_lab_ui.OPEN, False)
    if lab:
        st.session_state["fv_showing_lab"] = True
        titles[page] = ("Virtual Inspection Lab", "Practise on generated metal parts.")
    else:
        st.session_state.pop("fv_showing_lab", None)
    center = page == "Overview" and station_center.opened(role)
    wizard = (
        page == "Overview" and not center and st.session_state.get(physical_testing_ui.OPEN, False)
    )
    was_wizard = st.session_state.get("fv_showing_pt", False)
    st.session_state["fv_showing_pt"] = wizard
    focus_step = st.session_state.pop("fv_pt_focus", False)
    if was_wizard and not wizard:
        st.session_state.pop("fv_pt_values", None)
    if center:
        titles[page] = ("Station Health Center", "Maintenance and recovery")
    elif wizard:
        titles[page] = ("Physical Testing Wizard", "Metal V1 · Human review only")
    with content:
        history_status = presentation.page_header(
            titles[page][0],
            titles[page][1],
            "Local station"
            if center or wizard
            else "Synthetic only"
            if diagnostics or lab
            else (
                st.session_state["manual_group"]
                if manual
                else "Both categories"
                if page == "Model Catalog"
                else category
            ),
            can_save=not manual and page in {"Image inspection", "Compare", "Batch inspection"},
            action=(lambda: _overview_actions(role, center, wizard))
            if page == "Overview"
            else virtual_lab_ui.close_button
            if lab
            else None,
        )
        if center:
            station_center.render(engine.root, role)
        elif wizard:
            physical_testing_ui.render(role)
        elif manual:
            manual_ui.inspect(engine.root)
        elif page == "Overview":
            if category == "Cashew":
                statuses = engine.statuses()
            else:
                metal = (
                    metal_engine if metal_engine is not None else metalparts_ui.service(engine.root)
                )
                statuses = [
                    dict(metal.status(), name="Experimental MetalParts autoencoder"),
                    dict(
                        metalparts_ui.feature_service(engine.root).status(),
                        name="Experimental MetalParts feature memory",
                    ),
                ]
            dashboard_ui.dashboard(engine.root, role, category, statuses)
        elif lab:
            virtual_lab_ui.render()
        elif page == "Synthetic demo":
            demo_ui.render(engine.root)
        elif page == "Model Catalog":
            catalog_ui.render(
                BatchService(
                    engine,
                    metal_engine
                    if metal_engine is not None
                    else metalparts_ui.service(engine.root),
                    metalparts_ui.feature_service(engine.root),
                ),
                "cashew" if category == "Cashew" else "metalparts",
            )
        elif page == "Batch inspection":
            batch_ui.render(
                category,
                engine,
                metal_engine if metal_engine is not None else metalparts_ui.service(engine.root),
                metalparts_ui.feature_service(engine.root),
            )
        elif page == "Reports":
            _reports(engine.root)
        elif category == "MetalParts (experimental)":
            metal = metal_engine if metal_engine is not None else metalparts_ui.service(engine.root)
            if page in ("Image inspection", "Compare"):
                metalparts_ui.inspect(metal, compare=page == "Compare")
            else:
                metalparts_ui.research(metal.root)
        elif page in ("Image inspection", "Compare"):
            inspect(engine, engine.statuses(), compare=page == "Compare")
        else:
            research()
        if history_status is not None and st.session_state.get("fv_history_message"):
            history_status.warning(st.session_state["fv_history_message"])
        if page != "Overview":
            with st.container(key="fv-workspace-boundaries"):
                st.caption("Research prototype · Local CPU · No cloud inference")
                st.caption("PCB1: BLOCKED · PCB2: INCONCLUSIVE")
        with st.expander("Research and session boundaries"):
            st.write(
                "Research demonstration only. Not industrially validated. Do not use outputs "
                "for safety, food quality or automated acceptance decisions. High scores can "
                "reflect lighting or geometry; low scores do not establish defect absence."
            )
            st.caption(
                "Full images and notes stay in this session. Reports can keep scalar history. "
                "Manual cases retain a crop and observations. Model-based visual saves also "
                "retain a map. "
                "Clearing is not a secure memory-erasure guarantee. No cloud inference "
                "or application telemetry."
            )
    # Fill above navigation after rendering so newly created results are covered immediately.
    notice = presentation.navigation_notice(st.session_state)
    with navigation_notice:
        if notice:
            st.warning("Before navigating: " + notice)
        if notice or presentation.navigation_locked():
            st.toggle(
                "Lock navigation",
                key="fv_navigation_lock",
                help="Disable workspace and category changes. Clear and refresh still remove work.",
            )
    if previous is not None and (
        previous != page or was_lab != lab or was_wizard != wizard or focus_step
    ):
        presentation.focus_workspace(page, lab=lab, wizard=wizard)


if __name__ == "__main__":
    render(service())
