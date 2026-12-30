"""Manual inspection and named second observations, separate from model results."""

from base64 import b64encode
from hashlib import sha256
from importlib.resources import files
from io import BytesIO
from uuid import uuid4

from PIL import Image

from factoryvision.app import (
    language,
    presentation,
    reinspection_ui,
    root_cause_ui,
    shift_ui,
    trace_ui,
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
      draggable="false"><div class="box"></div></div>
    <output aria-live="polite"></output>""",
    css="""
    .frame {position:relative;max-width:100%;margin:auto;cursor:crosshair;touch-action:pinch-zoom;
            user-select:none;overflow:hidden;background:#141724}
    img {display:block;width:100%;height:100%;pointer-events:none}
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


def _draw(image, key):
    preview = image.copy()
    preview.thumbnail((1024, 520), Image.Resampling.BILINEAR)
    buffer = BytesIO()
    preview.save(buffer, format="PNG")
    default = st.session_state.get("manual_entry_initial", _DEFAULT)
    prefix = "manual_entry_" + st.session_state.get("manual_entry_sliders", "start")
    x = st.session_state.get(prefix + "x", default[::2])
    y = st.session_state.get(prefix + "y", default[1::2])
    box = (x[0], y[0], x[1], y[1])
    event = _DRAW(
        data={
            "box": box,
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
                st.session_state["manual_entry_initial"] = chosen
                st.session_state["manual_entry_sliders"] = uuid4().hex
                st.rerun()
    horizontal, vertical = st.columns(2)
    x = horizontal.slider("Horizontal region (%)", 0, 100, default[::2], key=prefix + "x")
    y = vertical.slider("Vertical region (%)", 0, 100, default[1::2], key=prefix + "y")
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
    st.caption("Full frame cleared. The selected crop expires after 30 days and the case after 90.")
    with st.container(horizontal=True):
        st.button("Next manual inspection", on_click=presentation.clear_inspection, type="primary")
        st.button(
            "Open case in Reports",
            on_click=_open_reports,
            args=(key,),
            disabled=presentation.navigation_locked(),
        )


def inspect(root):
    if "manual_receipt" in st.session_state:
        if st.session_state.pop("manual_release", False):
            receipt = st.session_state["manual_receipt"]
            presentation.clear_inspection()
            st.session_state["manual_receipt"] = receipt
        _receipt()
        return
    controls, _, preview, tools = presentation.inspection_layout(False)
    with controls:
        st.subheader("Inspection setup", anchor="inspection-setup")
        upload = presentation.inspection_input("product", compare=False)
        payload, _, permitted = presentation.permitted_input(upload, "product", "manual_ack")
        st.button("Clear manual inspection", on_click=presentation.clear_inspection)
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
    with tools:
        shift_ui.render(image, "manual")
    with preview:
        st.markdown("**Select the area to inspect**")
        st.caption("Drag across the image or adjust the sliders. Use 1–75% on each axis.")
        values = measure_input(image, sharpness=True, include_distribution=True)
        presentation.readings(values)
        presentation.camera_check(values)
        box = _draw(image, key)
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
                    f"Only this {crop.width} × {crop.height} crop will be saved. "
                    "The surrounding frame stays in this session."
                )
    with controls:
        st.subheader("Your observation")
        observation = _observation("manual_entry_")
        links = trace_ui.capture("manual")
        requested = False
        if access.actor():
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
        if links is None:
            return
        production = links.get("Image 001")
        group = st.session_state["manual_group"]
        source = st.session_state["inspect_source"]
        token = _token(key, box, source, group, observation, requested, production)
        consent = st.checkbox(
            "I may retain this crop and observation. They contain no sensitive data.",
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
    st.caption("Inspect the saved crop. Your observation will be kept alongside the original.")
    observation = _observation("second_" + case.version)
    if observation:
        token = _token(case.key, case.version, observation)
        confirm = st.checkbox(
            "I reviewed this crop and confirm my observation.", key="second_ok_" + token
        )
        if st.button(
            "Save second review", key="second_save_" + token, type="primary", disabled=not confirm
        ):
            store.second_review(root, case.key, case.version, observation, confirmed=confirm)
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
    st.caption(f"Selected region · Horizontal {x}–{r}% · Vertical {y}–{b}%")
    image = None
    if case.has_crop:
        image = store.load_crop(root, case.key, case.version)
        st.image(
            image,
            caption="Retained region",
            alt="Saved manual inspection crop",
            output_format="PNG",
            width=image.width,
        )
        st.caption("Crop expires " + utc(case.saved + PHOTO))
    else:
        st.caption("The crop has expired. Only the case details remain.")
    st.markdown("**First observation**")
    _line(case.first, case.author, case.saved)
    if case.second:
        st.markdown("**Second observation**")
        _line(case.second, case.reviewer, case.reviewed)
    elif case.status == store.PENDING:
        _second(root, case)
    root_cause_ui.case_panel(root, case)
    reinspection_ui.render(root, case, image=image)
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
    expected = st.session_state.pop("fv_dashboard_manual", None)
    entries = store.cases(root)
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
