"""Explicit synthetic validation demonstration with separate state and export namespace."""

from factoryvision import two_view_demo
from factoryvision.app import (
    activity,
    camera_center,
    insights_ui,
    pattern_ui,
    presentation,
    probe_ui,
    retrieval_ui,
    review_ui,
    stability_ui,
    study_ui,
    virtual_lab_ui,
)
from factoryvision.app.localized import st
from factoryvision.demo import NOTICE, build_demo, csv_bytes, json_bytes


def clear():
    stability_ui.clear()
    virtual_lab_ui.clear()
    probe_ui.close()
    review_ui.clear("demo")
    st.session_state.pop("synthetic_demo", None)
    for key in list(st.session_state):
        if key.startswith(("demo_motion_", "demo_region_", "demo_memory_")):
            st.session_state.pop(key)


def generate():
    demo = build_demo()
    clear()
    st.session_state["synthetic_demo"] = (demo, csv_bytes(demo.report), json_bytes(demo.report))
    activity.record_demo()


def motion_example():
    with st.expander("Two-view verification · Synthetic example"):
        st.caption(
            "Move or rotate the plate. The upper left and lower right pins estimate motion. "
            "The lower left pin checks the fit. Compare the amber mark with the plate and grid."
        )
        case = st.radio(
            "Mark in the second view",
            two_view_demo.CASES,
            index=None,
            horizontal=True,
            key="demo_motion_case",
        )
        if case is None:
            return
        left, middle, right = st.columns(3)
        shift = left.slider("Plate movement (px)", 0, 80, 48, key="demo_motion_shift")
        drop = middle.slider(
            "Vertical travel (px)",
            -8,
            8,
            0,
            key="demo_motion_drop",
            help="Positive values move the plate down.",
        )
        tilt = right.slider("Clockwise rotation (°)", -7, 7, 0, key="demo_motion_tilt")
        check = st.radio(
            "Lower left check pin", two_view_demo.CHECKS, horizontal=True, key="demo_motion_check"
        )
        extra = case != "Disappears" and st.checkbox(
            "Add a second amber mark", key="demo_motion_extra"
        )
        first, second = two_view_demo.views(
            case, shift, tilt=tilt, check=check, drop=drop, extra=extra
        )
        estimate = two_view_demo.assess(first, second)
        description = (
            f"Plate moved {shift} px right, {abs(drop)} px {'up' if drop < 0 else 'down'} "
            f"and rotated {tilt} degrees clockwise. Check pin {check}. "
            f"Amber mark {'duplicated' if extra else case}."
        )
        if estimate.predicted is not None and st.checkbox(
            "Show predicted positions", key="demo_motion_guides", value=True
        ):
            second = two_view_demo.guides(second, estimate)
            legend = "Cyan square · moves with plate. White ring · fixed in frame."
            description += " " + legend
            st.caption(legend + " Amber dot · observed position.")
        for column, pixels, title, alt in zip(
            st.columns(2),
            (first, second),
            ("Before", "After"),
            (
                "Plate with three pins and an amber mark",
                description,
            ),
            strict=True,
        ):
            with column:
                presentation.image_view(
                    pixels,
                    caption=title,
                    alt=alt,
                    key="motion-" + title,
                    action=f"Enlarge {title.lower()} view",
                )
        st.markdown(f"**{estimate.result}**")
        if estimate.degrees is not None:
            st.caption(
                f"Measured rotation {estimate.degrees:+.2f}° · "
                f"Check pin error {estimate.check_error:.2f} px"
            )
        if estimate.check_error is None:
            st.caption("A pin is missing or the pin spacing changed. Restore the pins to compare.")
        elif estimate.check_error > 2:
            st.caption(
                "The check pin misses its expected position by more than 2 px. Check alignment."
            )
        elif estimate.separation is not None and estimate.separation <= 6:
            st.caption("The two possible mark positions are too close. Increase plate movement.")
        elif estimate.distances is None:
            st.caption(
                "Two marks are visible. Remove the extra mark to compare a unique position."
                if extra
                else "The mark is absent in the second view. Its motion is unknown."
            )
        distances = estimate.distances
        if distances is not None:
            dx, dy = (b - a for a, b in zip(estimate.original, estimate.predicted, strict=True))
            st.caption(
                f"Distance from expected position · Moving with plate {distances[0]:.1f} px"
                f" · Fixed in frame {distances[1]:.1f} px"
            )
            st.caption(
                f"Predicted travel of the mark · X {dx:+.1f} px · Y {dy:+.1f} px · "
                f"Separation {estimate.separation:.1f} px. Positive Y points down."
            )
        st.caption(
            "Generated colours only · 3 px mark tolerance · The predicted positions must "
            "differ by more than 6 px. Distances within 3 px of each other "
            "remain ambiguous. A human must check the cause. This exercise cannot confirm "
            "a defect and is excluded from all exports."
        )


def _actions():
    with st.container(horizontal=True, gap="small", key="fv-demo-actions"):
        st.button("Generate synthetic demo", type="primary", on_click=generate)
        st.button(
            "Clear synthetic demo",
            on_click=clear,
            disabled="synthetic_demo" not in st.session_state,
        )


def render(root):
    if probe_ui.opened():
        stability_ui.clear()
        probe_ui.render(root)
        return
    st.warning(NOTICE)
    if "synthetic_demo" in st.session_state:
        st.warning(
            "Session-only reviews: Generating a new demo or clearing the current demo removes "
            "saved Human Review entries and unsaved edits. "
            "Save any edits and export your reviews before continuing."
        )
    bundle = st.session_state.get("synthetic_demo")
    if bundle is None:
        with st.container(horizontal=True, key="fv-demo-summary", gap="medium"):
            with st.container(border=True, key="fv-card-demo-empty", gap="small"):
                st.subheader("A complete workflow, without model weights")
                st.write(
                    "Generate two original geometric images and one deliberately invalid input, "
                    "then practice validation, Human Review and exports. "
                    "No model or weights required."
                )
                _actions()
                presentation.lab_entry()
                st.info(
                    "No demonstration has run. Generate explicitly; "
                    "no files are written automatically."
                )
            probe_ui.entry(root)
        stability_ui.render(root)
        camera_center.rehearsal()
        return
    _actions()
    st.caption("For capture diagnostics, export any reviews and clear the synthetic demo first.")
    demo, csv_export, json_export = bundle
    st.markdown("[Review & exports](#demo-review-exports)")
    with st.container(key="fv-demo-images"):
        for column, image, row, alt in zip(
            st.columns(2),
            demo.images,
            demo.report.rows[:2],
            presentation.SYNTHETIC_IMAGE_ALTS,
            strict=True,
        ):
            with column.container(border=True, gap="xsmall"):
                presentation.image_view(
                    image,
                    caption=row.image_id + " · Generated geometry",
                    width="stretch",
                    alt=f"{row.image_id}: {alt}",
                    key="demo-" + row.image_id,
                )
                st.caption(f"{row.width} × {row.height} RGB · Valid input")
    summary = st.container(horizontal=True, key="fv-demo-summary", gap="medium")
    with summary.container(border=True, key="fv-card-demo-validation", gap="small"):
        st.subheader("Input validation")
        st.caption("2 accepted · 1 rejected · Inference not executed")
        presentation.table(
            [
                {
                    "Input": row.image_id,
                    "Validation": "Valid" if row.validation_status == "demo_valid" else "Rejected",
                    "Score": "Not computed",
                }
                for row in demo.report.rows
            ],
            "demo",
        )
        st.caption(
            "Demo 003 contains deliberately invalid bytes. Scores, thresholds and research "
            "flags remain null; validation is not a defect decision."
        )
    with summary.container(border=True, key="fv-card-demo-exports", gap="small"):
        st.subheader("Demo exports", anchor="demo-review-exports")
        st.caption("Validation records only · synthetic-workflow-v1")
        st.download_button(
            "Download synthetic demo CSV",
            csv_export,
            file_name=demo.report.demo_id + ".csv",
            mime="text/csv; charset=utf-8",
            on_click="ignore",
            key="demo_csv",
            width="stretch",
        )
        st.download_button(
            "Download synthetic demo JSON",
            json_export,
            file_name=demo.report.demo_id + ".json",
            mime="application/json",
            on_click="ignore",
            key="demo_json",
            width="stretch",
        )
        st.caption(
            "Synthetic warning retained; no model identity. These are separate from "
            "Quality Control Research Reports."
        )
        st.caption(
            "Category selection does not make these geometric examples category-matched "
            "research data."
        )
        with st.expander("Demo document identity"):
            st.code(demo.report.demo_id, language=None)
    motion_example()
    insights_ui.synthetic_regions()
    pattern_ui.render()
    retrieval_ui.demo()
    study_ui.render()
    with st.expander("Human Review & review exports"):
        review_ui.render("demo", demo.report)
