"""Shared local presentation and session lifecycle; no model or dataset operations."""

from base64 import b64encode
from datetime import UTC, datetime
from functools import lru_cache
from importlib.resources import files
from io import BytesIO

from PIL import Image

from factoryvision.app import (
    activity,
    appearance,
    camera_center,
    golden_ui,
    history_ui,
    language,
    pixel_ui,
    recipe_ui,
    shift_ui,
    trace_ui,
)
from factoryvision.app.localized import st
from factoryvision.app.typography import font_styles
from factoryvision.inference import inspection_access as access
from factoryvision.inference.capture_series import LIMIT, Series
from factoryvision.inference.input_quality import measure_input
from factoryvision.inference.manual_store import GROUPS

SYNTHETIC_IMAGE_ALTS = (
    "Teal rectangle on a dark background",
    "Yellow circle on a dark background",
)

# A static observer alongside the native Streamlit control. Never interpolate
# camera data or any other widget state into the component source.
_camera_signal = st.components.v2.component(
    "camera_signal",
    html=(
        '<div class="fv-camera-signal" role="status" aria-atomic="true">Checking preview…</div>'
        '<dl class="fv-camera-modes" aria-label="Browser-reported camera modes" hidden>'
        '<dt>Exposure</dt><dd data-mode="exposure"></dd>'
        '<dt>Manual exposure</dt><dd data-mode="manual"></dd>'
        '<dt>Focus</dt><dd data-mode="focus"></dd></dl>'
    ),
    js=files("factoryvision.app").joinpath("camera_signal.mjs").read_text(encoding="utf-8"),
    isolate_styles=False,
)


def styling():
    # Packaged, constant CSS/font bytes only; no user content or JavaScript.
    css = files("factoryvision.app").joinpath("workbench.css").read_text(encoding="utf-8")
    if appearance.dark():
        css += files("factoryvision.app").joinpath("dark.css").read_text(encoding="utf-8")
    st.html(font_styles() + css)
    # Only the two fixed locales and packaged code enter this script.
    locale = "el" if language.greek() else "en"
    script = (
        files("factoryvision.app").joinpath("widget_accessibility.js").read_text(encoding="utf-8")
    )
    st.html(
        f"<script>document.documentElement.lang='{locale}';\n{script}</script>",
        unsafe_allow_javascript=True,
    )


WORKSPACES = {
    "Overview": "Overview",
    "Image inspection": "Inspect",
    "Compare": "Compare",
    "Batch inspection": "Batch",
    "Reports": "Reports",
    "Model Catalog": "Models",
    "Research results": "Research",
    "Synthetic demo": "Demo",
}


def header():
    symbol = files("factoryvision.app").joinpath("brand.webp").read_bytes()
    logo = b64encode(symbol).decode("ascii")
    with st.container(
        key="fv-app-header", horizontal=True, vertical_alignment="center", gap="xsmall"
    ):
        with st.container(width="content"):
            _brand(logo)
        with st.container(
            key="fv-display-controls", width="content", horizontal=True, gap="xsmall"
        ):
            language.selector()
            appearance.selector()


def _brand(logo):
    st.html(
        '<header class="fv-workbench-header">'
        f'<img alt="" width="54" height="36" src="data:image/webp;base64,{logo}">'
        "<strong>FactoryVision AI</strong>"
        "<small>V3.3</small></header>"
    )


def navigation_locked():
    return st.session_state.get("fv_navigation_lock", False)


def navigation():
    # One shared page state. Only the compact picker or the full row is visible at a time.
    with st.container(key="fv-category"):
        if st.session_state.get("workspace_page") == "Image inspection" and st.session_state.get(
            "manual_mode"
        ):
            category = st.session_state.get("active_category", "Cashew")
            st.selectbox(
                "Product group",
                GROUPS,
                key="manual_group",
                label_visibility="collapsed",
                disabled=navigation_locked(),
                on_change=clear_inspection,
            )
        else:
            # Manual mode unmounts the AI picker. Restore its last choice on return.
            if "model_category" not in st.session_state:
                st.session_state["model_category"] = st.session_state.get(
                    "active_category", "Cashew"
                )
            category = st.selectbox(
                "Category",
                ["Cashew", "MetalParts (experimental)"],
                key="model_category",
                label_visibility="collapsed",
                format_func=lambda value: value.split(" ")[0],
                disabled=navigation_locked(),
            )
    with st.container(key="fv-picker"):
        page = st.selectbox(
            "Workspace",
            list(WORKSPACES),
            format_func=WORKSPACES.get,
            key="workspace_page",
            disabled=navigation_locked(),
            label_visibility="collapsed",
        )
    with st.container(horizontal=True, key="fv-routes", gap=None):
        for index, (target, label) in enumerate(WORKSPACES.items()):
            st.button(
                label,
                type="tertiary",
                key="fv-route-current" if page == target else f"fv-route-{index}",
                on_click=navigate,
                args=(target,),
                disabled=page == target or navigation_locked(),
            )
    return category, page


def focus_workspace(page, *, lab=False, wizard=False):
    # A different static script per destination lets Streamlit remount the effect even
    # on consecutive page changes. The lab is a subview within Demo.
    position = len(WORKSPACES) + int(wizard) if lab or wizard else tuple(WORKSPACES).index(page)
    st.html(
        "<script>/* "
        + str(position)
        + """ */
    requestAnimationFrame(() => requestAnimationFrame(() => {
        const heading = document.querySelector('.st-key-fv-page-header h1');
        if (heading) {
            if (location.hash) {
                history.replaceState(history.state, '', location.pathname + location.search);
            }
            heading.setAttribute('tabindex','-1');
            heading.focus({preventScroll:true});
            heading.closest('[data-testid="stMain"]')?.scrollTo({top:0, behavior:'instant'});
        }
    }));
    </script>""",
        unsafe_allow_javascript=True,
    )


def page_header(title, description, category, *, can_save=False, action=None):
    with st.container(
        horizontal=True, vertical_alignment="center", key="fv-page-header", gap="small"
    ):
        if title in ("Inspect", "Compare models"):
            icon = "crop_free" if title == "Inspect" else "compare"
            st.markdown(f":material/{icon}:", width="content")
        st.title(title, width="content")
        st.caption(f"{category} · {description}")
        if action:
            action()
        if title == "Inspect":
            st.toggle(
                "Manual inspection",
                key="manual_mode",
                on_change=clear_inspection,
                disabled=navigation_locked(),
                help="Inspect any product without AI. Switching clears this input and its review.",
            )
        return history_ui.run_control() if can_save else None


@lru_cache(maxsize=1)
def _overview_samples():
    """Only these built-in PNGs may outlive navigation as inline images."""
    from factoryvision.demo import build_demo

    def inline(payload):
        return "data:image/png;base64," + b64encode(payload).decode("ascii")

    samples = []
    for payload in build_demo().images:
        with Image.open(BytesIO(payload)) as source, BytesIO() as thumbnail:
            source.resize((96, 80), Image.Resampling.BILINEAR).save(thumbnail, format="PNG")
            samples.append((inline(payload), inline(thumbnail.getvalue())))
    return tuple(samples)


def image_view(
    image, *, caption, alt, key, width="stretch", action=None, measurements=None, thumbnail=None
):
    """Fit the complete image, with optional detail and persistent visual context."""
    # The Overview supplies a pre-sized thumbnail. Uploads retain native encoding.
    with st.container(key="fv-image-" + key, gap="xsmall"):
        preview = image if thumbnail is None else thumbnail
        st.image(preview, caption=caption, alt=alt, width=width)
        if measurements is not None:
            readings(measurements)
        with st.expander(
            (action or "Enlarge: " + alt) + " · Complete image", key="fv-expand-" + key
        ):
            with st.container(key="fv-whole-" + key, gap="xsmall"):
                st.image(image, caption=caption, alt="Complete view: " + alt, width="stretch")
            with st.expander("Magnified detail: " + alt, key="fv-detail-" + key, type="compact"):
                st.caption(
                    "Display enlargement adds no image information. "
                    "Tab into detail and use arrow keys to pan; Shift+Tab returns here."
                )
                with st.container(horizontal=True, key="fv-detail-layout-" + key):
                    with st.container(key="fv-context-" + key, gap="xsmall"):
                        st.caption("Whole-image context")
                        st.image(
                            image,
                            caption=caption,
                            alt="Context for magnified detail: " + alt,
                            width="stretch",
                        )
                    with (
                        st.container(key="fv-pan-" + key, height=300),
                        st.container(key="fv-magnified-" + key),
                    ):
                        st.image(
                            image,
                            caption=caption,
                            alt="Magnified detail: " + alt,
                            width="stretch",
                        )


def brightness_panel(values):
    rows = (
        ("Mean", f"{values['luma_mean']:.2f}"),
        ("Minimum", values["luma_min"]),
        ("Maximum", values["luma_max"]),
        ("Black pixels (0)", f"{values['black_luma_pixels']:,}"),
        ("White pixels (255)", f"{values['white_luma_pixels']:,}"),
    )
    st.html(
        '<section class="fv-brightness" aria-label="Input brightness">'
        "<h3>Input brightness</h3><p>Full image · 8-bit luma (0–255)</p><dl>"
        + "".join(f"<dt>{label}</dt><dd>{value}</dd>" for label, value in rows)
        + "</dl></section>"
    )


def set_capture_reference(reading=None):
    for key in ("capture_reference", "capture_series", "capture_recorded", "capture_order"):
        st.session_state.pop(key, None)
    if reading is not None:
        st.session_state["capture_reference"] = reading
        record_capture(reading)


def record_capture(reading):
    series = st.session_state.get("capture_series", ())
    if len(series) < LIMIT and not st.session_state.get("capture_recorded"):
        point = (reading["luma_mean"], reading["edge_contrast_rms"])
        st.session_state.pop("capture_order", None)
        st.session_state["capture_series"] = (*series, point)
        st.session_state["capture_recorded"] = True


def _signed(value):
    if value is None:
        return "—"
    return f"{value:+.2f}" if round(value, 2) else "0.00"


def _largest(values):
    """Report the earliest reading with the largest absolute deviation."""
    if values[0] is None:
        return "unavailable"
    index, amount = max(enumerate(values[1:], 2), key=lambda pair: abs(pair[1]))
    if not round(amount, 2):
        return "0.00 at display precision"
    return f"{_signed(amount)} at reading {index}"


def _undo_reading():
    points = st.session_state.get("capture_series", ())
    if len(points) > 1:
        st.session_state["capture_series"] = points[:-1]
        st.session_state.pop("capture_recorded", None)
        st.session_state.pop("capture_order", None)


_SHOT_GUIDE = (
    "Keep the target still. Use as reference to start.",
    "Repeat with the same framing and lighting.",
    "Repeat once more with the same setup.",
    "Change just one condition, such as lighting. Keep the target fixed.",
    "Repeat with that same change.",
    "Restore the original setup. Wait for the preview to settle.",
)


def _trial_panel(label, metric):
    """Local labels and validated measurements only."""
    rows = (
        ("1–3 · Mean", f"{metric.baseline_mean:.2f}"),
        ("Initial range", f"{metric.baseline_min:.2f}–{metric.baseline_max:.2f}"),
        ("4–5 · Mean", f"{metric.changed_mean:.2f} ({_signed(metric.changed_minus_baseline)})"),
        ("6 · Return", f"{metric.return_value:.2f} ({_signed(metric.return_minus_baseline)})"),
    )
    return (
        f'<section class="fv-brightness fv-trial" aria-label="{label} comparison">'
        f"<h3>{label}</h3><p>Return {metric.return_position} initial range</p><dl>"
        + "".join(f"<dt>{term}</dt><dd>{value}</dd>" for term, value in rows)
        + "</dl></section>"
    )


def _six_shot_guide(series):
    count = len(series.points) if series else 0
    if count != 6 and st.session_state.get("camera_paused"):
        return
    with st.expander("Six-shot check", key="fv-six-shot"):
        if count > 6:
            st.caption(
                "This check needs exactly six readings. Save the series before starting "
                "again, or undo extra readings if the first six followed the guide."
            )
            return
        source = st.session_state["inspect_source"]
        if source == "Upload":
            st.caption("Upload rehearsal only. Files cannot verify a physical camera.")
        st.caption("1–3 · Same setup / 4–5 · One change / 6 · Original setup")
        if count < 6:
            st.markdown(f"**Next · {count + 1} of 6**  \n{_SHOT_GUIDE[count]}")
            if count:
                st.caption("Use Record reading for each new frame at the reference size.")
            return
        if not st.checkbox("I recorded the six readings in this order.", key="capture_order"):
            return
        st.caption(
            "Values in parentheses show changes from the mean of 1–3. "
            "The range check uses unrounded values, including both endpoints."
        )
        summary = series.six_shot()
        panels = _trial_panel("Brightness", summary["mean_luma"])
        if summary["edge_contrast_rms"] is not None:
            panels += _trial_panel("Edge RMS", summary["edge_contrast_rms"])
        st.html(f'<div class="fv-trial-grid">{panels}</div>')
        if summary["edge_contrast_rms"] is None:
            st.caption("Edge RMS unavailable for a single pixel.")
        st.caption(
            "If the return differs, repeat after checking framing and exposure. "
            "This comparison cannot establish a cause or a quality limit."
        )
        if access.can("export"):
            st.download_button(
                "Download six-shot JSON",
                access.download(series.json_bytes(source, six_shot=True)),
                file_name="capture-six-shot.json",
                mime="application/json",
                on_click="ignore",
                icon=":material/download:",
            )


def capture_trend(current, same_size):
    points = st.session_state["capture_series"]
    reference = st.session_state["capture_reference"]
    series = Series(reference["width"], reference["height"], points)
    st.markdown("**Capture stability**")
    st.caption(f"{len(points)} of {LIMIT} readings · First reading is the reference.")
    with st.container(horizontal=True, gap="small"):
        if same_size and len(points) < LIMIT:
            st.button(
                "Record reading",
                disabled=st.session_state.get("capture_recorded", False),
                on_click=record_capture,
                args=(current,),
            )
        if len(points) > 1:
            st.button("Undo last reading", on_click=_undo_reading)
    _six_shot_guide(series)
    if current is not None and not st.session_state.get("capture_recorded"):
        st.caption("The current preview is outside the recorded series.")
    if len(points) < 2:
        if same_size and st.session_state.get("capture_recorded"):
            st.caption("Take another photo or choose another file to record a change.")
        return
    if len(points) == LIMIT:
        st.caption(
            "Series full. Download your readings before replacing the reference."
            if access.can("export")
            else "Series full. Replacing the reference clears it."
        )
    levels, edges = zip(*points, strict=True)
    ranges = f"Brightness range {min(levels):.2f}–{max(levels):.2f}"
    if edges[0] is not None:
        ranges += f" · Edge contrast range {min(edges):.2f}–{max(edges):.2f}"
    st.caption(ranges)
    changes = series.changes
    light_change, edge_change = zip(*changes, strict=True)
    st.caption(
        "Largest departures from the reference · "
        f"Brightness {_largest(light_change)} · Edge contrast {_largest(edge_change)}."
    )
    relative = st.toggle("Chart changes from reference")
    brightness, contrast = zip(*(changes if relative else points), strict=True)
    label = " change" if relative else ""
    chart = {"Reading": list(range(1, len(points) + 1)), "Brightness" + label: list(brightness)}
    if contrast[0] is not None:
        chart["Edge contrast" + label] = list(contrast)
    if language.greek():
        chart = {language.translate(k): v for k, v in chart.items()}
    st.line_chart(chart, x=next(iter(chart)), y=list(chart)[1:], height=200)
    with st.expander("Recorded values"):
        st.caption(
            "Changes are recorded values minus reading 1. Only recorded readings are included."
        )
        table(
            [
                {
                    "Reading": i,
                    "Brightness": f"{level:.2f}",
                    "Change in brightness": _signed(d_level),
                    "Edge RMS": "—" if rms is None else f"{rms:.2f}",
                    "Change in RMS": _signed(d_rms),
                }
                for i, ((level, rms), (d_level, d_rms)) in enumerate(
                    zip(points, changes, strict=True), 1
                )
            ],
            "capture-series",
        )
        st.caption(
            "JSON includes source type, dimensions, readings and changes. "
            "No photos, filenames, dates or device identifiers. Keep the file private."
        )
        if access.can("export"):
            st.download_button(
                "Download readings JSON",
                access.download(series.json_bytes(st.session_state["inspect_source"])),
                file_name="capture-readings.json",
                mime="application/json",
                on_click="ignore",
                icon=":material/download:",
            )


def capture_comparison(values):
    reference = st.session_state.get("capture_reference")
    if reference is not None and "capture_series" not in st.session_state:
        # A session started with the previous single-reference viewer.
        set_capture_reference(reference)
        if values is None or any(reference[k] != values[k] for k in reference):
            st.session_state.pop("capture_recorded", None)
    if values is None and reference is None:
        return
    fields = ("width", "height", "luma_mean", "edge_contrast_rms")
    current = {k: values[k] for k in fields} if values is not None else None
    with st.expander("Compare capture readings", key="fv-capture-comparison"):
        if reference is None:
            st.caption("Keep these readings to compare the next shot of the same scene.")
            _six_shot_guide(None)
            st.button("Use as reference", on_click=set_capture_reference, args=(current,))
        else:
            same_size = current is not None and all(
                current[k] == reference[k] for k in ("width", "height")
            )
            st.caption(f"Reference · {reference['width']} × {reference['height']} px")
            rows = ["| Measurement | Reference | Change |", "|---|---:|---:|"]
            for label, key in (
                ("Mean brightness", "luma_mean"),
                ("Edge contrast (RMS)", "edge_contrast_rms"),
            ):
                before = reference[key]
                reading = f"{before:.2f}" if before is not None else "Unavailable"
                change = "—"
                if same_size and before is not None and current[key] is not None:
                    difference = current[key] - before
                    change = _signed(difference)
                rows.append(f"| {label} | {reading} | {change} |")
            st.markdown("\n".join(rows))
            if current is None:
                st.caption("Waiting for a valid image to compare.")
            elif not same_size:
                st.caption(
                    f"Current image · {current['width']} × {current['height']} px. "
                    "Match the reference dimensions to compare."
                )
            else:
                st.caption("Change is current minus reference. Keep framing consistent.")
            capture_trend(current, same_size)
            # Keep series resets out of the one-click recording path.
            count = len(st.session_state["capture_series"])
            with st.expander("Manage reference", key=f"capture_actions_{count}"):
                if count > 1:
                    st.warning(
                        f"Changing the reference clears all {count} readings. "
                        + (
                            "Download them first under Recorded values."
                            if access.can("export")
                            else ""
                        )
                    )
                else:
                    st.caption("Changing the reference clears the current reading.")
                if current is not None:
                    st.button(
                        "Replace reference",
                        disabled=current == reference and count == 1,
                        on_click=set_capture_reference,
                        args=(current,),
                    )
                st.button("Remove reference", on_click=set_capture_reference)


def camera_check(values):
    when = st.session_state.get("fv_camera_at")
    if st.session_state.get("inspect_source") != "Camera" or not when:
        return
    if st.button(
        "Use reading on dashboard",
        help="Share time, dimensions, brightness and edge contrast for this session only.",
    ):
        st.session_state["fv_camera_check"] = (
            when,
            values["width"],
            values["height"],
            values["luma_mean"],
            values["edge_contrast_rms"],
        )
    if st.session_state.get("fv_camera_check", (None,))[0] == when:
        st.caption("Reading shared with Overview until forgotten or this session ends.")


def readings(values):
    edge = values["edge_contrast_rms"]
    labels = (
        ("Brightness", f"{values['luma_mean']:.2f}"),
        ("Edge contrast", f"{edge:.2f}" if edge is not None else "Unavailable"),
        ("Image size", f"{values['width']} × {values['height']}"),
    )
    counts = values["luma_bins"]
    peak = max(counts)
    bars = "".join(
        f'<i style="height:{count / peak:.4%}" '
        f'title="{i * 16}–{i * 16 + 15} · {language.label(f"{count:,}")} px"></i>'
        for i, count in enumerate(counts)
    )
    histogram = (
        '<span class="fv-distribution" role="img" aria-label="Brightness distribution, '
        f'16 bins from dark to light. Peak count {peak:,} pixels.">{bars}</span>'
    )
    cells = "".join(
        f"<div><dt>{label}</dt><dd>{value}{histogram if index == 0 else ''}</dd></div>"
        for index, (label, value) in enumerate(labels)
    )
    st.html(f'<dl class="fv-readings">{cells}</dl>')


def input_viewer(image, *, compare, tools, category, model_id=None):
    """Measure before resizing. Keep secondary controls outside the frame and setup grid."""
    camera = not compare and st.session_state.get("inspect_source") == "Camera"
    values = None
    with st.container(key="fv-input-viewer", gap="xsmall"):
        if not compare and image is not None:
            pixel_ui.inspect(image)
        else:
            st.markdown("**Input preview**")
        if image is None:
            paused = camera and st.session_state.get("camera_paused")
            action = "Go to Inspection setup and upload"
            prompt = "Select a permitted PNG or JPEG to preview it here."
            denied = ""
            if paused:
                action = "Go to Inspection setup and restart the camera"
                prompt = "Check your camera and framing before restarting."
            elif camera:
                action = "Go to Inspection setup"
                prompt = "Take a still photo of a permitted subject."
                # The browser switches prompts locally. No permission state goes to Python.
                denied = (
                    '<div class="fv-denied-preview">'
                    "<h2>Camera access denied</h2>"
                    "<p>You can still preview a PNG or JPEG using Upload.</p></div>"
                )
            st.html(
                '<div class="fv-empty-viewer fv-empty-inspect">'
                f'<p class="fv-viewer-kicker">{"CAMERA" if camera else "IMAGE"} INPUT</p>'
                '<div class="fv-frame-prompt">'
                f"<h2>{'Camera stopped' if paused else 'Waiting for a frame'}</h2>"
                f"<p>{prompt}</p></div>"
                f"{denied}</div>"
            )
            st.markdown(f"[{action}](#inspection-setup)")
            if (
                not camera
                and not compare
                and not st.session_state.get("input_digest")
                and golden_ui.PIN not in st.session_state
            ):
                lab_entry()
        else:
            if not compare:
                values = measure_input(image, sharpness=True, include_distribution=True)
                with tools:
                    shift_ui.render(image, category)
            image.thumbnail((1024, 1024))
            image_view(
                image,
                caption="Validated RGB · preview only",
                alt="Input image",
                key="input-preview",
                action="Enlarge",
                measurements=values,
            )
            with st.container(key="fv-mobile-setup"):
                st.markdown("[Inspection setup and run](#inspection-setup)")
    if not compare:
        with tools:
            if values is not None:
                with st.expander("Frame details"):
                    brightness_panel(values)
                    edge = values["edge_contrast_rms"]
                    reading = f"{edge:.2f}" if edge is not None else "Unavailable"
                    st.html(
                        '<section class="fv-brightness fv-sharpness" aria-label="Image sharpness">'
                        "<h3>Image sharpness</h3>"
                        f"<dl><dt>Edge contrast (RMS)</dt><dd>{reading}</dd></dl>"
                        "<p>Use the same scene, scale and lighting. Texture, exposure and noise "
                        "can also change the reading.</p></section>"
                    )
            if camera and values is not None:
                camera_check(values)
            capture_comparison(values)
            recipe_ui.render(values, category, model_id)


def inspection_layout(compare):
    layout = st.container(horizontal=True, key="fv-inspection-layout", gap="medium")
    viewer = layout.container(key="fv-inspection-evidence", gap="xsmall")
    controls = layout.container(key="fv-inspection-setup", gap="xsmall")
    preview = viewer.container(key="fv-inspection-preview", gap="xsmall")
    tools = st.container(key="fv-frame-tools", gap="small")
    return controls, st.container(key="fv-inspection-output"), preview, tools


VIEW_LABELS = ("Original", "Heatmap", "Overlay", "Reconstruction / reference")


def result_images(view, display=None, *, reference=True, key="result"):
    """Present existing display pixels; no scoring, normalization or image edits."""

    def show(label):
        if label == "Reconstruction / reference":
            if view["reconstruction"] is not None:
                image_view(
                    view["reconstruction"],
                    caption="Reconstructed RGB",
                    alt="Model RGB reconstruction",
                    key=key + "-reconstruction",
                )
            elif reference and view["reference"] is not None:
                image_view(
                    view["reference"],
                    caption="Frozen spatial mean reference",
                    alt="Frozen spatial reference image",
                    key=key + "-reference",
                )
            else:
                st.html(
                    '<div class="fv-unavailable-spatial">'
                    "<strong>No RGB reconstruction</strong>"
                    "<p>This model produces anomaly features, not an RGB reconstruction.</p>"
                    "</div>"
                )
                st.caption("Reconstruction unavailable for this method")
        else:
            name, caption, alt = {
                "Original": ("original", "Original RGB", "Input image"),
                "Heatmap": ("heatmap", "Relative anomaly intensity", "Relative anomaly map"),
                "Overlay": (
                    "overlay",
                    "45% heatmap overlay",
                    "Input image with relative anomaly map",
                ),
            }[label]
            image_view(view[name], caption=caption, alt=alt, key=key + "-" + name)

    with st.container(key="fv-spatial-viewer-" + key, gap="xsmall"):
        if display is None:
            for tab, label in zip(st.tabs(VIEW_LABELS), VIEW_LABELS, strict=True):
                with tab:
                    show(label)
        else:
            show(display)


def comparison_view():
    with st.container(key="fv-comparison-toolbar", gap="xsmall"):
        st.subheader("Side-by-side evidence", anchor="comparison-results")
        st.caption(
            "Same input · Selection order · Each map has its own relative scale. "
            "Raw scores use different units and cannot rank models."
        )
        return st.radio("View for all models", VIEW_LABELS, index=2, horizontal=True)


def comparison_panels(results, render_result):
    """Keep complete method panels in selection order, with at most two per row."""
    display = comparison_view()
    with st.container(horizontal=True, key="fv-comparison-grid", gap="medium"):
        for result in results:
            with st.container(key="fv-comparison-method-" + result.model_id):
                render_result(result, display)


def diagnostics(values, key):
    """Native metrics with enough room for full values at every panel width."""
    with st.container(border=True, key="fv-diagnostics-" + key, gap="xsmall"):
        st.markdown("**Model diagnostics**")
        with st.container(horizontal=True, key="fv-metrics-" + key, gap="small"):
            for index, (label, value) in enumerate(values):
                with st.container(key=f"fv-metric-{key}-{index}"):
                    st.metric(label, value)


def table(data, key):
    with st.container(key="fv-table-" + key):
        st.table(data)


def legend(ceiling):
    st.html(
        '<div class="fv-legend" aria-hidden="true">'
        '<span style="background:#FFF7BC"></span>'
        '<span style="background:#FEC44F"></span>'
        '<span style="background:#D95F0E"></span>'
        '<span style="background:#993404"></span></div>'
    )
    st.caption(
        f"Pale yellow 0 → amber → dark orange {ceiling:.6g} raw map intensity. "
        "Per-image maximum normalization; not a defect probability. "
        "Image geometry is preserved."
    )


def navigate(page):
    if not navigation_locked():
        st.session_state["workspace_page"] = page


def _launch_lab():
    if not navigation_locked():
        navigate("Synthetic demo")
        st.session_state["fv_lab_request"] = True


def lab_entry():
    st.button(
        "Virtual Inspection Lab",
        key="fv_open_lab",
        icon=":material/science:",
        on_click=_launch_lab,
        disabled=navigation_locked(),
        help="Open Demo to practise on generated metal parts. Leaving Inspect clears its setup.",
    )


def inspection_input(category, *, compare):
    """Mount only the selected acquisition widget. Compare always uses uploads."""
    metal = category == "MetalParts"
    permission = "manual_ack" if category == "product" else ("metal_ack" if metal else "cashew_ack")
    if not compare:
        source = st.radio(
            "Image source",
            ("Upload", "Camera"),
            horizontal=True,
            width="stretch",
            key="inspect_source",
            on_change=clear_inspection,
            kwargs={"reset_source": False},
            label_visibility="collapsed",
            help="Switching source clears the image, readings, review and permission.",
        )
        if source == "Camera":
            if st.session_state.get("camera_paused"):
                st.caption("Reconnect the intended camera and check browser permissions.")
                if st.session_state.get("capture_series"):
                    st.caption(
                        "Restarting or switching to Upload clears the readings. "
                        "Review them first under Compare capture readings."
                    )
                st.button(
                    "Restart camera",
                    on_click=clear_inspection,
                    kwargs={"reset_source": False},
                )
                return None
            generation = st.session_state.get("camera_generation", 0)
            with st.container(key="fv-live-camera", gap="xsmall"):
                st.caption(
                    "Check the framing before each shot. If the preview freezes, stop the camera."
                )
                photo = st.camera_input(
                    f"Take a {category} photo",
                    key=f"camera_{generation}",
                    resolution="720p",
                    on_change=changed_capture,
                    args=(permission,),
                )
                _camera_signal(key=f"camera_signal_{generation}", data={"greek": language.greek()})
                if (
                    photo is not None
                    and st.session_state.get("fv_review_single_bundle") is not None
                ):
                    st.caption(
                        "Stopping clears results and review notes. "
                        + ("Export saved reviews first." if access.can("export") else "")
                    )
                st.button(
                    "Stop camera",
                    on_click=clear_inspection,
                    kwargs={"reset_source": False, "pause_camera": True},
                    help="Clear the photo, review, permission and results. Keep recorded readings.",
                )
                if photo is None:
                    camera_center.live(generation)
            return photo
    prefix = "metal_upload" if metal else "upload"
    upload = st.file_uploader(
        f"Choose a {category} image",
        type=["png", "jpg", "jpeg"],
        max_upload_size=8,
        label_visibility="collapsed",
        key=f"{prefix}_{st.session_state.get(prefix + '_generation', 0)}",
        on_change=changed_capture,
        args=(permission,),
    )
    if upload is not None:
        st.caption("Add files replaces this image and clears its results.")
    return upload


def permitted_input(upload, category, key):
    """Tie confirmation to the exact validated candidate, including non-widget replacements."""
    import hashlib

    payload = upload.getvalue() if upload is not None else None
    digest = hashlib.sha256(payload).hexdigest() if payload is not None else None
    if st.session_state.get("input_digest") != digest:
        changed_capture(key)
        st.session_state["input_digest"] = digest
    empty_manual = key == "manual_ack" and payload is None
    if empty_manual:
        # Explicitly reset the mounted checkbox in the browser as well as the server.
        st.session_state[key] = False
    confirmed = st.checkbox(
        f"I confirm this is a permitted {category} image, not an official test image.",
        key=key,
        disabled=empty_manual or st.session_state.get("camera_paused", False),
    )
    return payload, digest, confirmed


def _clear_manual():
    trace_ui.clear("manual")
    trace_ui.clear("single")
    for key in list(st.session_state):
        if key.startswith("manual_entry_") or key in (
            "manual_receipt",
            "manual_ack",
            "manual_release",
        ):
            st.session_state.pop(key, None)


def changed_capture(permission_key):
    pixel_ui.clear()
    _clear_manual()
    if st.session_state.get("inspect_source") == "Camera":
        st.session_state["fv_camera_at"] = datetime.now(UTC)
    else:
        st.session_state.pop("fv_camera_at", None)
    st.session_state.pop("capture_recorded", None)
    st.session_state[permission_key] = False


def clear_inspection(*, reset_source=True, pause_camera=False, keep_setup=False):
    from factoryvision.app import review_ui

    review_ui.clear("single")
    st.session_state.pop("fv_camera_at", None)
    _clear_manual()
    pin = st.session_state.get(golden_ui.PIN)
    if not keep_setup or not pin or pin.source != "Upload":
        golden_ui.remove()
    # Next part returns to Upload. Only an explicit switch back to the
    # matching camera may reuse a camera pin. Never reopen the camera here.
    if (
        not keep_setup
        and pin
        and (reset_source or pin.source != st.session_state.get("inspect_source"))
    ):
        st.session_state.pop(golden_ui.PIN, None)
    if pause_camera:
        # Unmount the widget. Keep only the numeric series available for review.
        st.session_state["camera_paused"] = True
        st.session_state.pop("capture_recorded", None)
    else:
        st.session_state.pop("camera_paused", None)
        set_capture_reference()
    recipe_ui.clear()
    shift_ui.clear()
    pixel_ui.clear()
    st.session_state.pop("input_digest", None)
    for key in (
        "results",
        "request_identity",
        "metal_result",
        "metal_results",
        "metal_request",
        "cashew_ack",
        "metal_ack",
    ):
        st.session_state.pop(key, None)
    st.session_state["cashew_ack"] = False
    st.session_state["metal_ack"] = False
    if reset_source:
        st.session_state["inspect_source"] = "Upload"
    for prefix in ("upload", "metal_upload", "camera"):
        generation = st.session_state.get(prefix + "_generation", 0)
        st.session_state.pop(f"{prefix}_{generation}", None)
        st.session_state[prefix + "_generation"] = generation + 1


def _manual():
    if not navigation_locked():
        st.session_state["manual_mode"] = True
        navigate("Image inspection")


def manual_shortcut():
    st.button(
        "Manual without AI",
        on_click=_manual,
        disabled=navigation_locked(),
        icon=":material/edit_note:",
    )


def open_history():
    if not navigation_locked():
        if not history_ui.saving():
            st.session_state["fv_history_mode"] = "read"
        navigate("Reports")


def overview(category, statuses, root, *, station_checks):
    ready = sum(row["available"] for row in statuses)
    layout = st.container(horizontal=True, key="fv-overview-layout", gap="medium")
    with layout.container(border=True, key="fv-card-start", gap="small"):
        st.caption("SINGLE IMAGE   /   " + category.upper())
        st.subheader("Inspect a frame" if ready else "Check your first image")
        st.write("Upload a file or take a still photo to check brightness, detail and dimensions.")
        with st.container(horizontal=True, gap="small", key="fv-overview-actions"):
            st.button(
                "Start inspection" if ready else "Open Inspect",
                icon=":material/center_focus_strong:",
                type="secondary" if ready else "primary",
                on_click=navigate,
                args=("Image inspection",),
            )
            st.button(
                "Compare models" if ready else "Open Compare",
                icon=":material/compare:",
                on_click=navigate,
                args=("Compare",),
            )
            st.button(
                "Open Batch",
                icon=":material/grid_view:",
                on_click=navigate,
                args=("Batch inspection",),
            )
        manual_shortcut()
        st.markdown("**Try the workflow with sample images**")
        st.caption(
            "Practice validation, review and export with synthetic shapes. "
            "The demo performs no neural inference and produces no anomaly scores."
        )
        st.button(
            "Open synthetic demo",
            type="primary",
            on_click=navigate,
            args=("Synthetic demo",),
            icon=":material/science:",
        )
        # A navigation rerun can retire Streamlit media while these previews still load.
        with (
            st.expander("Preview synthetic inputs"),
            st.container(horizontal=True, gap="small", key="fv-sample-strip"),
        ):
            for number, (image, thumbnail) in enumerate(_overview_samples(), 1):
                image_view(
                    image,
                    thumbnail=thumbnail,
                    caption=f"Synthetic example {number}",
                    width=96,
                    alt=SYNTHETIC_IMAGE_ALTS[number - 1],
                    key=f"overview-{number}",
                    action=f"Expand {number}",
                )
    with layout.container(border=True, key="fv-card-workflow", gap="small"):
        st.subheader("Local model readiness")
        st.markdown(f"**{ready} of {len(statuses)} local methods ready · {category}**")
        st.caption(
            "Verified artifacts are required for inference. Synthetic Demo is always available."
            if ready
            else "Missing weights are expected on a fresh install. Preview and Demo are available."
        )
        with st.expander("Local model readiness", expanded=bool(ready)):
            st.caption(
                "Six registered methods across two categories. Registration is not readiness."
            )
            availability(statuses)
        st.button("Open Model Catalog", on_click=navigate, args=("Model Catalog",))
        st.markdown("**Local storage**")
        history_ui.overview(root)
        st.button("Inspection history", icon=":material/history:", on_click=open_history)
        st.caption(
            "Images and reviews stay in memory. Export your work before leaving or refreshing."
            if access.can("export")
            else "Session notes disappear when you leave. Only supervisors can export inspections."
        )
    station_checks()
    activity.render()
    with st.expander("First-session guide"):
        for number, title, body in (
            ("01", "Generate examples", "Open Demo, then generate the synthetic inputs."),
            ("02", "Review validation", "See valid and rejected inputs. No defect prediction."),
            (
                "03",
                "Try review and export",
                "Practice Human Review and download synthetic JSON/CSV.",
            ),
        ):
            with st.container(key="fv-workflow-step-" + number, gap="xxsmall"):
                st.markdown(f"**{number} · {title}**")
                st.write(body)
    with st.container(key="fv-overview-boundaries", gap="xsmall"):
        st.markdown("**Research boundaries**")
        st.write(
            "Research demonstration. Not validated for industrial acceptance, "
            "food safety or automated product-quality decisions."
        )
        st.caption("PCB1: BLOCKED · PCB2: INCONCLUSIVE · RobustAD: NOT CLEARED")
        st.caption(
            "MetalParts: exploratory-only. Cashew official test already observed. "
            "Human Review is not verified ground truth. Real Cashew pilot: BLOCKED."
        )


def setup_help():
    with st.expander("Model files missing? Local setup guide", expanded=False):
        st.write(
            "The source package includes the interface and recorded research summaries. "
            "Datasets, trained checkpoints and pretrained weights are separate local assets. "
            "An unavailable model cannot run; this app never downloads or trains automatically."
        )
        st.markdown(
            "**Existing research workspace:** launch from its root so the approved relative "
            "artifact paths resolve. Restore the verified artifacts if missing or damaged. "
            "Renaming another checkpoint will not pass the identity checks.\n\n"
            "**Fresh checkout:** read `docs/local-demo.md` for installation and "
            "`docs/reproduction.md` for licensed-data prerequisites and guarded training commands. "
            "New experiments require their own provenance review and explicit model registration; "
            "they do not replace the frozen demo artifacts automatically."
        )


def availability(statuses):
    table(
        [
            {
                "Model": row["name"],
                "Local availability": "Ready" if row["available"] else "Unavailable",
            }
            for row in statuses
        ],
        "availability",
    )
    if any(not row["available"] for row in statuses):
        st.caption(
            "Unavailable methods need their exact verified local artifacts. "
            "Registration describes a method; it does not make it ready for inference."
        )
        with st.expander("Artifact verification details"):
            for row in statuses:
                if not row["available"]:
                    st.write(f"{row['name']}: {row['reason']}")
        setup_help()


def navigation_notice(state):
    """Describe existing cleanup without retaining data or reading review content."""
    notice = _navigation_notice(state)
    if golden_ui.STATE in state:
        removal = "Changing workspace, product, mode or source clears the golden reference."
        return notice + "\n" + removal if notice else removal
    return notice


def _navigation_notice(state):
    extra = ""
    if state.get("fv_lab_trace") and state["fv_lab_trace"][2]:
        return "Changing category or workspace clears the practice trace."
    if state.get("fv_dataset_open") or state.get("fv_lot_marks"):
        extra = "Changing category or workspace clears draft dataset rows and lot registrations. "
    if state.get("synthetic_demo") is not None:
        return (
            "Changing workspace or category clears the synthetic demo and its Human Review "
            "notes, including unsaved edits. Download any exports first."
        )
    if state.get("manual_mode") and state.get("manual_entry_id"):
        return "Switching workspace, product or mode clears the frame and unsaved observation."
    plan = state.get("batch_plan")
    if state.get("batch_report") is not None or (plan is not None and plan.items):
        return (
            extra
            + "Changing category or leaving Batch Inspection and Reports clears batch inputs, "
            "results and Human Review notes. A completed batch and saved reviews are retained "
            "between those two workspaces. "
            + (
                "Save and export notes first; unsaved edits may be lost."
                if access.can("export")
                else "Unsaved edits may be lost."
            )
        )
    if extra:
        return extra.strip()
    uploads = any(
        state.get(f"{prefix}_{state.get(prefix + '_generation', 0)}")
        for prefix in ("upload", "metal_upload", "batch_upload", "camera")
    )
    if (
        uploads
        or any(state.get(key) is not None for key in ("results", "metal_result", "metal_results"))
        or any(key.startswith("fv_review_") for key in state)
    ):
        return (
            "Switching workspace or category clears the current image, results and Human Review "
            "notes." + (" Save and export first." if access.can("export") else "")
        )
    if state.get("capture_reference") is not None:
        return "Changing workspace or category clears the saved capture reference."
    return None


def steps():
    for column, title, body in zip(
        st.columns(3),
        ("01 · Choose", "02 · Inspect", "03 · Compare"),
        (
            "Select a category and compatible local models.",
            "Upload a permitted image, then explicitly run CPU inference.",
            "Review maps, model-specific scores and measured latency.",
        ),
        strict=True,
    ):
        with column.container(border=True):
            st.markdown(f"**{title}**")
            st.caption(body)


def switch_category(category):
    if st.session_state.get("active_category") == category:
        return
    from factoryvision.app import review_ui

    review_ui.clear()
    _clear_manual()
    golden_ui.remove()
    st.session_state["batch_ack"] = False
    trace_ui.clear("batch")
    set_capture_reference()
    recipe_ui.clear()
    shift_ui.clear()
    pixel_ui.clear()
    st.session_state.pop("input_digest", None)
    for key in (
        "results",
        "request_identity",
        "metal_result",
        "metal_results",
        "metal_request",
        "batch_plan",
        "batch_report",
        "batch_exports",
        "synthetic_demo",
        "batch_signature",
        "batch_started",
        "batch_attempt",
        "batch_progress",
        "batch_failure",
        "batch_detail",
        "batch_region_filter",
        "batch_budget_error",
        "batch_archive_view",
        "cashew_ack",
        "metal_ack",
    ):
        st.session_state.pop(key, None)
    st.session_state["cashew_ack"] = False
    st.session_state["metal_ack"] = False
    st.session_state["inspect_source"] = "Upload"
    st.session_state.pop("camera_paused", None)
    # New widget identities release references to previous category uploads.
    for prefix in ("upload", "metal_upload", "batch_upload", "camera"):
        generation = st.session_state.get(f"{prefix}_generation", 0)
        st.session_state.pop(f"{prefix}_{generation}", None)
        st.session_state[f"{prefix}_generation"] = generation + 1
    st.session_state["active_category"] = category


def inference_failure(error):
    # Do not render exception text: tensor/backend errors may contain private paths.
    code = "MEMORY_LIMIT" if isinstance(error, MemoryError) else "EXECUTION_ERROR"
    st.error(
        f"{code} · CPU inference could not finish. Clear the image and retry with a smaller "
        "supported image or one model at a time. If it persists, restart the local app and "
        "verify the original model artifacts. No result was retained for this attempt."
    )
