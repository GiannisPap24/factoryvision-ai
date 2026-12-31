"""Session-only visual aid for a compatible, usable pair of matte plate captures."""

from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import surface_difference as difference


def _legend(opacity):
    if opacity == 0:
        st.caption(
            "Grayscale only. Increase opacity to see differences. Stripes mark excluded edges."
        )
        return
    samples = "".join(
        f'<span><i style="background:{color}" aria-hidden="true"></i>'
        f"{level}{'+' if level == 255 else ''}</span>"
        for level, color in difference.STOPS
    )
    st.html(f'<div class="fv-difference-scale">{samples}</div>')
    if opacity is None:
        st.caption("Fixed colour scale · Absolute luma difference. Stripes exclude unpaired edges.")
    else:
        st.caption(
            "Map colours before blending. Small changes fade into the image. "
            "Stripes mark excluded edges."
        )


def _grid(view):
    rows = []
    for label, peaks in zip(("Top", "Middle", "Bottom"), view.peaks(), strict=True):
        cells = "".join(f"<td>{peak:.1f}</td>" for peak in peaks)
        rows.append(f'<tr><th scope="row">{label}</th>{cells}</tr>')
    st.html(
        '<table class="fv-region-grid fv-difference-grid">'
        "<caption>Largest difference in each region</caption>"
        '<thead><tr><th scope="col">Region</th><th scope="col">Left</th>'
        '<th scope="col">Center</th><th scope="col">Right</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _controls(key):
    mode = st.radio(
        "Difference view",
        ("Overlay", "Map only"),
        horizontal=True,
        key=key + "mode",
    )
    opacity = st.slider(
        "Overlay opacity (%)", 0, 100, 75, 5, disabled=mode != "Overlay", key=key + "opacity"
    )
    compensate = st.checkbox(
        "Subtract median brightness change",
        key=key + "compensate",
        help=(
            "Subtract the median signed change over the overlap. This can hide widespread changes."
        ),
    )
    return compensate, opacity if mode == "Overlay" else None


def _preview(view, opacity, compensate, coverage):
    if opacity == 0:
        alt = "Current grayscale area with unpaired edges excluded"
    elif opacity is None:
        alt = "Absolute differences on the aligned sample grid"
    else:
        alt = "Absolute differences over the current grayscale area"
    image = view.render(opacity)
    st.image(image, alt=alt, width="stretch", output_format="PNG")
    _legend(opacity)
    mean = view.mean
    displayed = "<" + language.label("0.001") if 0 < mean < 0.001 else language.label(f"{mean:.3f}")
    st.caption(
        language.message(
            "Grid {} × {} · Overlap {}% · Mean difference {}",
            *image.size,
            language.label(f"{coverage:.2f}"),
            displayed,
        )
    )
    if compensate:
        st.caption(
            language.message(
                "Subtracted {} luma units. Broad changes may disappear.",
                language.label(f"{view.correction:+.1f}"),
            )
        )


def render(result):
    data = difference.build(result)
    if data is None:
        st.caption(
            "Surface difference map unavailable. Check framing and image quality before retaking."
        )
        return
    key = "manual_entry_difference_" + st.session_state["manual_entry_id"]
    with st.expander("Surface difference map", icon=":material/layers:", expanded=True):
        st.caption(
            "The reference is shifted to match the current view. Check edges against the original. "
            "Lighting, texture and alignment can all produce differences."
        )
        with st.container(key="fv-difference-layout"):
            preview = st.container(key="fv-difference-preview", gap="xsmall")
            with st.container(key="fv-difference-tools", gap="small"):
                compensate, opacity = _controls(key)
                view = data.view(compensate=compensate)
                _grid(view)
            with preview:
                _preview(view, opacity, compensate, data.coverage)
        st.caption(
            "Small marks can disappear at this scale. This view cannot identify a defect. "
            "The original image, quality checks and saved crop stay unchanged."
        )
