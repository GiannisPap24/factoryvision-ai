"""Manual inspection and named second observations, separate from model results."""

from base64 import b64encode
from hashlib import sha256
from importlib.resources import files
from io import BytesIO
from uuid import uuid4

from PIL import Image

from factoryvision.app import (
    annotation_ui,
    golden_ui,
    language,
    measurement_check_ui,
    measurement_ui,
    presentation,
    reinspection_ui,
    root_cause_ui,
    shift_ui,
    surface_map_ui,
    surface_report_ui,
    surface_workflow_ui,
    trace_ui,
)
from factoryvision.app import (
    metal_surface_ui as surface_ui,
)
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as store
from factoryvision.inference.input_quality import measure_input
from factoryvision.inference.uploads import InputRejected, decode_upload
from factoryvision.inference.visual_store import ORDINARY, PHOTO, utc

_DRAW = st.components.v2.component(
    "manual_region",
    html="""
    <div class="frame"><img alt="Manual inspection frame. Select a region with the controls below."
      draggable="false"><div class="box"></div><div class="roi" hidden></div></div>
    <output aria-live="polite"></output>""",
    css="""
    .frame {position:relative;max-width:100%;margin:auto;cursor:crosshair;touch-action:pinch-zoom;
            user-select:none;overflow:hidden;background:#141724}
    img {display:block;width:100%;height:100%;pointer-events:none}
    .roi {position:absolute;box-sizing:border-box;pointer-events:none;border:3px dashed #ffdc58;
          box-shadow:inset 0 0 0 1px #111827,0 0 0 1px #111827}
    .box {position:absolute;box-sizing:border-box;border:2px solid white;pointer-events:none;
          outline:2px solid #2437e8;box-shadow:0 0 0 100vmax #10142159, inset 0 0 0 1px #111827}
    output {display:block;font:normal .94rem/1.5 system-ui;color:var(--fv-muted,#424858);
            font-variant-numeric:tabular-nums;padding-top:8px}""",
    js=files("factoryvision.app").joinpath("manual_region.mjs").read_text(encoding="utf-8"),
)
_DEFAULT = (25, 25, 75, 75)


def housekeeping(root):
    try:
        store.expire(root)
    except store.ManualError:
        st.warning("Manual case expiry could not be verified. Check local storage.")


def _token(*values):
    return sha256(repr(values).encode()).hexdigest()


def _observation(prefix):
    defect = st.selectbox(
        "Defect type",
        store.DEFECTS,
        index=None,
        key=prefix + "defect",
        placeholder="Choose an observation",
    )
    if defect in (store.CLEAR, store.UNCERTAIN):
        level = "None" if defect == store.CLEAR else "Undetermined"
        st.caption("Severity · " + level)
    else:
        level = st.selectbox(
            "Severity",
            store.SEVERITIES,
            index=None,
            key=prefix + "severity",
            placeholder="Choose severity",
        )
    if defect and level:
        return store.Observation(defect, level)
    return None


def _reset_crop():
    # Neither a dragged rectangle nor a slider value can cross the mode boundary.
    st.session_state.pop("manual_entry_initial", None)
    st.session_state["manual_entry_sliders"] = uuid4().hex


def _draw(image, key, profile=None, *, extra=False):
    preview = image.copy()
    preview.thumbnail((1024, 520), Image.Resampling.BILINEAR)
    buffer = BytesIO()
    preview.save(buffer, format="PNG")
    scope = "manual_entry_extra_" if extra else "manual_entry_"
    default = st.session_state.get(scope + "initial", _DEFAULT)
    prefix = scope + st.session_state.get(scope + "sliders", "start")
    x = st.session_state.get(prefix + "x", default[::2])
    y = st.session_state.get(prefix + "y", default[1::2])
    box = (x[0], y[0], x[1], y[1])
    event = _DRAW(
        data={
            "box": box,
            "roi": profile.roi if profile else None,
            "greek": language.greek(),
            "width": preview.width,
            "height": preview.height,
            "preview": b64encode(buffer.getvalue()).decode("ascii"),
        },
        key="manual_entry_canvas_" + key,
        on_region_change=lambda: None,
    )
    if event.region is not None:
        try:
            if type(event.region) is not list:
                raise store.ManualError()
            chosen = tuple(event.region)
            store.coordinates(image.size, chosen)
        except store.ManualError:
            st.warning("Region unchanged. Use the sliders below.")
        else:
            if chosen != box:
                st.session_state[scope + "initial"] = chosen
                st.session_state[scope + "sliders"] = uuid4().hex
                st.rerun()
    horizontal, vertical = st.columns(2)
    x = horizontal.slider(
        "Additional region X (%)" if extra else "Horizontal region (%)",
        0,
        100,
        default[::2],
        key=prefix + "x",
    )
    y = vertical.slider(
        "Additional region Y (%)" if extra else "Vertical region (%)",
        0,
        100,
        default[1::2],
        key=prefix + "y",
    )
    return x[0], y[0], x[1], y[1]


def _open_reports(key):
    if not presentation.navigation_locked():
        st.session_state["manual_open"] = True
        st.session_state["manual_jump"] = key
        presentation.navigate("Reports")


def _receipt():
    key, requested = st.session_state["manual_receipt"]
    st.success(f"Manual case {key[:12]} saved.")
    st.write("Awaiting a different supervisor’s review." if requested else "Observation recorded.")
    st.caption("Full frame cleared. Selected crops expire after 30 days and the case after 90.")
    golden_ui.status()
    with st.container(horizontal=True):
        st.button(
            "Next manual inspection",
            on_click=presentation.clear_inspection,
            kwargs={"keep_setup": True},
            type="primary",
        )
        st.button(
            "Open case in Reports",
            on_click=_open_reports,
            args=(key,),
            disabled=presentation.navigation_locked(),
        )


def inspect(root):
    prior_map = st.session_state.pop(surface_map_ui.STATE, None)
    prior_extra = st.session_state.pop(surface_map_ui.DRAFT, None)
    prior_line = st.session_state.pop(annotation_ui.DRAFT, None)
    prior_check = st.session_state.pop(measurement_check_ui.STATE, None)
    if "manual_receipt" in st.session_state:
        if st.session_state.pop("manual_release", False):
            receipt = st.session_state["manual_receipt"]
            presentation.clear_inspection(keep_setup=True)
            st.session_state["manual_receipt"] = receipt
        _receipt()
        return
    controls, _, preview, tools = presentation.inspection_layout(False)
    with controls:
        st.subheader("Inspection setup", anchor="inspection-setup")
        metal = surface_ui.select()
        upload = presentation.inspection_input("product", compare=False)
        payload, _, permitted = presentation.permitted_input(upload, "product", "manual_ack")
        st.button("Clear manual inspection", on_click=presentation.clear_inspection)
        if metal:
            golden_ui.status()
    image = None
    if payload is not None:
        try:
            image = decode_upload(payload)
        except InputRejected as exc:
            controls.error(str(exc))
    if image is None:
        with preview:
            presentation.input_viewer(None, compare=False, tools=tools, category="manual")
        controls.caption("Choose any permitted product. No model files are required.")
        return
    if "manual_entry_id" not in st.session_state:
        st.session_state["manual_entry_id"] = uuid4().hex
    key = st.session_state["manual_entry_id"]
    profile = None
    checking = False
    comparison = None
    ready = True
    if metal:
        with controls:
            profile = surface_ui.setup(image)
            checking = st.toggle(
                "Check measurement repeatability",
                key="manual_entry_check_mode",
                on_change=_reset_crop,
                help="Switching modes discards the current draft. A check never saves a case.",
            )
            if profile is None:
                if golden_ui.STATE in st.session_state:
                    st.warning(golden_ui.mismatch())
                else:
                    st.warning("Open Station setup and correct the settings to continue.")
            elif not checking:
                comparison = golden_ui.evaluate(image, profile, permitted)
                if golden_ui.STATE in st.session_state:
                    st.markdown("[View golden reference](#golden-reference)")
    with tools:
        shift_ui.render(image, "manual")
    if checking:
        if profile:
            measurement_check_ui.render(
                image, profile, key, permitted, controls, preview, _draw, prior_check, prior_line
            )
        return
    with preview:
        values = measure_input(image, sharpness=True, include_distribution=True)
        if profile:
            reading = surface_ui.quality(image, profile, comparison)
            if golden_ui.STATE in st.session_state:
                ready = golden_ui.panel(comparison, permitted)
            st.caption("Dashed line · Inspection area. Solid line · Crop to retain.")
        else:
            st.markdown("**Select the area to inspect**")
            presentation.readings(values)
        st.caption("Drag across the image or adjust the sliders. Use 1–75% on each axis.")
        if not metal:
            presentation.camera_check(values)
        box = _draw(image, key, profile)
        if profile:
            with st.expander("View without markings"):
                st.image(
                    image,
                    alt="Full frame without selection outlines",
                    output_format="PNG",
                    width="stretch",
                )
        try:
            crop = store.region(image, box)
        except store.ManualError as exc:
            st.warning(str(exc))
            crop = None
        else:
            with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
                st.image(
                    crop,
                    caption="Selected region",
                    alt="Exact RGB region to retain",
                    output_format="PNG",
                    width=min(256, crop.width),
                )
                st.caption(
                    language.message(
                        "Primary crop · {} × {} px. Only confirmed regions are retained.",
                        *crop.size,
                    )
                    if profile
                    else f"Only this {crop.width} × {crop.height} crop will be saved. "
                    "The surrounding frame stays in this session."
                )
    if metal:
        with tools, st.expander("Full frame readings"):
            presentation.readings(values)
            presentation.camera_check(values)
        if not profile or not ready:
            return
        if golden_ui.STATE not in st.session_state:
            with controls:
                surface_ui.reference(image, profile, reading, permitted)
    with controls:
        st.subheader("Your observation")
        surface = None
        if profile:
            observation, surface = surface_ui.observe(
                profile, reading, box, drift=bool(comparison and comparison.warnings)
            )
        else:
            observation = _observation("manual_entry_")
        links = trace_ui.capture("manual")
        requested = False
        if access.actor():
            if surface and observation.defect != store.CLEAR:
                requested = True
                st.caption("Saving will request a second review from a different supervisor.")
            else:
                requested = st.checkbox(
                    "Request second review",
                    key="manual_entry_request",
                    help="A different supervisor can review the crop for 30 days.",
                )
            st.caption("Protected station · Crop 30 days · Case 90 days.")
        else:
            st.caption(
                "Owner mode · Unencrypted local storage · Crop 30 days · Case 90 days. "
                "Second review requires a protected station from the start."
            )
        if crop is None:
            st.caption("Adjust the region to save. Your observation is still here.")
            return
        if not permitted or not observation:
            st.caption("Confirm image permission and complete the observation to save.")
            return
        annotation = None
        additional = ()
        if store.can_annotate(surface, observation, box):
            binding = _token(key, box, surface, observation)
            if min(crop.size) < 2 or max(crop.size) > 8 * min(crop.size):
                st.caption("Widen the narrow side of the crop to draw a line.")
            elif st.toggle(
                "Annotate finding",
                key="manual_entry_annotate_" + binding,
                help="Changing the crop, setup or finding or turning this off clears the line.",
            ):
                st.markdown("[Edit line on crop](#line-annotation)")
                if prior_map and prior_map.binding == binding:
                    st.session_state[surface_map_ui.STATE] = prior_map
                    if prior_map.editing is not None and prior_extra:
                        st.session_state[surface_map_ui.DRAFT] = prior_extra
                with preview:
                    annotation = annotation_ui.edit(crop, observation.defect, binding, prior_line)
                if annotation is None:
                    st.session_state.pop(surface_map_ui.STATE, None)
                    st.session_state.pop(surface_map_ui.DRAFT, None)
                    st.caption("Add at least two points or turn off annotation to continue.")
                    return
                st.markdown("[Review measurements](#trace-measurements)")
                with preview:
                    annotation = measurement_ui.edit(
                        annotation,
                        crop.size,
                        box,
                        surface,
                        binding,
                        st.session_state[annotation_ui.DRAFT][1],
                    )
                if annotation is None:
                    st.caption(
                        "Complete the measurement options or switch them off to save the line "
                        "alone."
                    )
                    return
                st.caption(
                    "The line and its location review expire with the crop after 30 days. "
                    "Saving the first line upgrades this station's manual store."
                )
                if annotation.scale or annotation.grade:
                    st.caption(
                        "Reference values and provisional severity expire with the line. Saving "
                        "these details upgrades the manual store again."
                    )
                with preview:
                    additional = surface_map_ui.edit(
                        image,
                        crop,
                        box,
                        observation,
                        surface,
                        annotation,
                        binding,
                        prior_map,
                        prior_extra,
                        _draw,
                    )
                if additional is None:
                    st.markdown("[Finish or cancel the current finding](#surface-map)")
                    return
                if additional:
                    st.markdown("[Review surface map](#surface-map)")
                    st.caption(
                        language.message(
                            "Findings {} · Regions {}. Map details expire with the crops "
                            "in 30 days. "
                            "The first mapped save requires V1.6 for this store and its backups.",
                            1 + len(additional),
                            len({box, *(f.box for f in additional)}),
                        )
                    )
        if links is None:
            return
        production = links.get("Image 001")
        group = st.session_state["manual_group"]
        source = st.session_state["inspect_source"]
        token = _token(
            key,
            box,
            source,
            group,
            observation,
            requested,
            production,
            surface,
            annotation,
            additional,
        )
        if surface:
            st.caption(
                "This case also retains the station settings, quality warnings and manual outcome."
            )
        scale_verified = False
        if additional and annotation.scale:
            scale_verified = st.checkbox(
                "I verified both physical scales across all marked regions in this image.",
                key="manual_entry_map_scale_" + token,
            )
            if not scale_verified:
                return
        consent = st.checkbox(
            "I may retain all listed crops, lines, assessments and observations. "
            "I checked every region for sensitive content."
            if additional
            else "I may retain this crop, line and observation. They contain no sensitive data."
            if annotation
            else "I may retain this crop and observation. They contain no sensitive data.",
            key="manual_entry_confirm_" + token,
        )
        if st.button(
            "Save manual case",
            type="primary",
            width="stretch",
            disabled=not consent,
            key="manual_entry_save_" + token,
            icon=":material/bookmark_add:",
        ):
            try:
                store.create(
                    root,
                    key,
                    payload,
                    permitted=permitted,
                    confirmed=consent,
                    source=source,
                    product=group,
                    box=box,
                    observation=observation,
                    surface=surface,
                    annotation=annotation,
                    additional=additional,
                    map_confirmed=consent and bool(additional),
                    map_scale_verified=scale_verified,
                    request_review=requested,
                    production=production,
                )
            except (InputRejected, store.ManualError) as exc:
                st.error(str(exc))
            else:
                st.session_state["manual_receipt"] = (key, requested)
                st.session_state["manual_release"] = True
                st.rerun()


def _line(observation, actor, stamp):
    st.markdown(f"**{observation.defect}** · Severity {observation.severity}")
    st.caption(language.message("{} · {}", actor or language.label("Local owner"), utc(stamp)))


def _second(root, case):
    if not access.can("second_review") or access.actor() == case.author:
        st.info(
            "A different supervisor must record the second observation before the crop expires."
        )
        return
    if not st.toggle("Review this region", key="manual_review_" + case.version):
        return
    if case.additional:
        st.caption("Assess finding 1 separately, then review the location of every finding.")
    else:
        st.caption("Inspect the saved crop. Your observation will be kept alongside the original.")
    if case.first.defect == "Scratch" and case.annotation and case.annotation.grade:
        st.caption(
            "Assess the primary trace independently. A different or undetermined severity "
            "blocks quality approval."
        )
    observation = _observation("second_" + case.version)
    location = None
    if case.additional:
        location = surface_map_ui.locations(case)
        if not all(location):
            return
    elif case.annotation:
        location = annotation_ui.location(case)
        if not location:
            return
    if observation:
        token = _token(case.key, case.version, observation, location)
        confirm = st.checkbox(
            "I reviewed all mapped regions and confirm the locations and primary observation."
            if case.additional
            else "I reviewed this crop and confirm my observation.",
            key="second_ok_" + token,
        )
        if st.button(
            "Save second review", key="second_save_" + token, type="primary", disabled=not confirm
        ):
            store.second_review(
                root, case.key, case.version, observation, confirmed=confirm, location=location
            )
            st.session_state["manual_jump"] = case.key
            st.session_state["manual_notice"] = (
                "Second review saved. Both observations are preserved."
            )
            st.rerun()


def _details(root, case):
    st.markdown(f"**Manual · {case.key[:12]}** · {case.status}")
    st.caption(
        f"{case.product} · {case.source} · {case.frame[0]} × {case.frame[1]} pixels · "
        f"Case expires {utc(case.saved + ORDINARY)}"
    )
    trace_ui.saved(case.production)
    x, y, r, b = case.box
    if not case.additional:
        st.caption(f"Selected region · Horizontal {x}–{r}% · Vertical {y}–{b}%")
    image = None
    if case.has_crop:
        images = store.load_map(root, case.key, case.version) if case.additional else None
        image = images[case.box] if images else store.load_crop(root, case.key, case.version)
        if not images:
            st.image(
                image,
                caption="Retained region",
                alt="Saved manual inspection crop",
                output_format="PNG",
                width=image.width,
            )
        st.caption("Crop expires " + utc(case.saved + PHOTO))
        if images:
            surface_map_ui.saved(case, images)
        elif case.annotation:
            annotation_ui.saved(case, image)
            measurement_ui.saved(case)
    else:
        st.caption("The crop has expired. Only the case details remain.")
    if case.surface:
        surface_ui.details(case.surface)
    st.markdown("**First observation**")
    _line(case.first, case.author, case.saved)
    if case.second:
        st.markdown("**Second observation**")
        _line(case.second, case.reviewer, case.reviewed)
    elif case.status == store.PENDING:
        _second(root, case)
    root_cause_ui.case_panel(root, case)
    reinspection_ui.render(root, case, image=image)
    if case.surface:
        surface_workflow_ui.render(root, case)
    if case.surface and access.can("export"):
        surface_report_ui.render(root, case)
    if access.can("delete"):
        with st.expander("Delete manual case", type="compact"):
            confirmed = st.checkbox(
                f"Delete manual case {case.key[:12]} permanently",
                key="manual_delete_ok_" + case.version,
            )
            if st.button(
                "Delete manual case", key="manual_delete_" + case.version, disabled=not confirmed
            ):
                store.remove(root, case.key, case.version, confirmed=confirmed)
                st.session_state["manual_notice"] = "Manual case deleted."
                st.rerun()


def _queue(root):
    jump = st.session_state.pop("manual_jump", None)
    target = st.session_state.pop("fv_surface_target", None)
    expected = st.session_state.pop("fv_dashboard_manual", None)
    entries = store.cases(root)
    if target:
        identity, version, number = target
        current = next(
            (e for e in entries if e.key == identity == jump and e.version == version), None
        )
        if not current or not 1 <= number <= len(current.findings):
            st.warning(
                "The finding changed or expired. Refresh surface analytics and select again."
            )
            return
        if current.additional:
            st.session_state["saved_map_" + version] = number - 1
        st.caption(language.message("Opened from surface analytics · Finding {}", number))
    if not root_cause_ui.jump_valid("Manual", entries):
        return
    if expected and not any(
        e.key == jump
        and e.version == expected
        and e.status == store.PENDING
        and e.author != access.actor()
        for e in entries
    ):
        st.warning("Review request changed. Return to the dashboard.")
        return
    if not entries:
        st.info("No manual cases saved yet.")
        return
    pending = [e for e in entries if e.status == store.PENDING]
    st.caption(
        f"{len(entries)} saved · {len(pending)} awaiting second review · "
        "Human observations only. No verified labels or predictions."
    )
    if jump:
        st.session_state["manual_pending"] = False
    only = st.checkbox("Awaiting second review only", key="manual_pending")
    visible = pending if only else entries
    if not visible:
        st.info("No cases awaiting a second review.")
        return
    visible = surface_workflow_ui.queue(visible, jump)
    if not visible:
        return
    options = {case.key: case for case in visible}

    def label(key):
        item = options[key]
        suffix = " · Reinspected" if item.repair else ""
        if item.causes:
            suffix += " · Cause " + item.causes[-1].finding.status
        return f"{key[:12]} · {item.product} · {item.first.defect} · {item.status}{suffix}"

    if jump in options:
        st.session_state["manual_selection"] = jump
    elif jump:
        st.warning("The requested case is no longer available.")
        return
    key = st.selectbox("Manual case", list(options), format_func=label, key="manual_selection")
    _details(root, options[key])


def reports(root):
    with st.container(border=True, key="fv-card-manual", gap="small"):
        st.subheader("Manual cases")
        st.caption("Review human observations separately from model results.")
        if not st.toggle("Open manual cases", key="manual_open"):
            return
        if notice := st.session_state.pop("manual_notice", None):
            st.success(notice)
        st.button("Refresh manual cases")
        cause_notice = root_cause_ui.pending("Manual")
        notice = reinspection_ui.pending("manual")
        try:
            _queue(root)
            root_cause_ui.stale(cause_notice)
            reinspection_ui.stale(notice)
        except store.ManualError as exc:
            st.warning(str(exc))
        if st.session_state.pop("manual_quality_attempt", False):
            st.warning("Action not saved. Refresh the case and review the current rule.")
