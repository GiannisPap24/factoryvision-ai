"""An explicit comparison of a generated source frame, reduction and native tiles."""

import json
from html import escape

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.domain import resolution as geo
from factoryvision.inference import dataset_resolution as service

PREFIX = panel.PREFIX + "resolution_"
CHOICES = {
    "Native tiles": geo.TILES,
    "Half resolution": geo.HALF,
    "Original frame": geo.ORIGINAL,
}
POSITIONS = ("Top left", "Top right", "Bottom left", "Bottom right")
FLAGS = {
    "over_limit": "The original exceeds 2.5 MP. Keep it as a reference. No proposal is created.",
    "coverage_gap": "Coverage gap. Restore missing tiles to inspect the full surface.",
    "misaligned_mask": "The mask is misaligned. Remove the simulated offset "
    "before comparing detail.",
    "changed_detail": "Marked pixels changed inside the covered area. Check the original mask.",
}


def _number(value, digits=0):
    text = f"{value:,.{digits}f}"
    return text.translate(str.maketrans(".,", ",.")) if language.greek() else text


def _controls():
    choice = st.radio("View strategy", tuple(CHOICES), horizontal=True, key=PREFIX + "mode")
    mode = CHOICES[choice]
    selected = None
    shifted = False
    if mode == geo.TILES:
        st.markdown("**Included tiles**")
        enabled = []
        for start in (0, 2):
            for index, column in enumerate(st.columns(2), start):
                code = geo.TILE_CODES[index]
                label = language.Literal(f"{code} · {language.label(POSITIONS[index])}")
                if column.checkbox(label, value=True, key=PREFIX + code):
                    enabled.append(code)
        selected = tuple(enabled)
        shifted = st.toggle("Simulate a one-pixel mask shift", key=PREFIX + "offset")
    return mode, selected, shifted


def _summary(data):
    coverage = data["coverage"]
    fine = data["marks"]["fine"]
    counts = (
        (
            "Source coverage",
            _number(100 * coverage["unique_source_pixels"] / data["source"]["pixels"], 2) + "%",
        ),
        ("Uncovered pixels", _number(coverage["uncovered_pixels"])),
        ("Fine mask retained", f"{fine['retained_pixels']} / {fine['source_pixels']}"),
        (
            "Mask alignment",
            language.label(
                "Mask aligned"
                if all(row["mask_aligned"] for row in data["views"])
                else "Misaligned"
            ),
        ),
    )
    cells = "".join(
        f"<div><dt>{escape(language.label(label))}</dt><dd>{escape(value)}</dd></div>"
        for label, value in counts
    )
    st.html(language.Literal(f'<dl class="fv-source-readings">{cells}</dl>'))
    if data["flags"]:
        for reason in data["flags"]:
            st.warning(FLAGS[reason])
    else:
        st.info("All source pixels and both markings are preserved. Practice only.")
    if data["mode"] == geo.TILES:
        st.caption(
            language.message(
                "64 px overlap between neighbours · {} source pixels seen more than once, "
                "counted once.",
                _number(coverage["overlap_pixels"]),
            )
        )


def _comparison(data, previews):
    st.markdown("**One-pixel line · Image above, mask below**")
    st.caption(
        "Both panels show the same source area. The white line is the generated mask. "
        "Contrast compares the line with a nearby background row on a 0–255 scale."
    )
    left, right = st.columns(2)
    with left:
        st.image(
            previews["before"],
            width="stretch",
            output_format="PNG",
            caption=language.message(
                "Source · Contrast {}", _number(data["source"]["fine_line_contrast"], 1)
            ),
            alt="Original one-pixel line and white mask on a black background",
        )
    with right:
        if previews["after"] is None:
            st.info("The fine line lies outside the selected tiles. Its contrast was not measured.")
            return
        row = next(view for view in data["views"] if view["fine_line_contrast"] is not None)
        alt = (
            "Fine line after reduction with an empty mask"
            if data["mode"] == geo.HALF
            else (
                "Native line with a deliberately shifted mask"
                if data["mask_offset_x"]
                else "Native line with its aligned mask"
            )
        )
        st.image(
            previews["after"],
            width="stretch",
            output_format="PNG",
            caption=language.message(
                "{} · Contrast {}", row["id"], _number(row["fine_line_contrast"], 1)
            ),
            alt=alt,
        )


def _readings(data):
    items = []
    for row in data["views"]:
        dims = f"{row['width']} × {row['height']} px"
        start = language.message("Origin ({}, {})", *row["source_bounds_xyxy"][:2])
        info = language.message(
            "Brightness {} · Edge RMS {}",
            _number(row["luma_mean"], 2),
            _number(row["edge_contrast_rms"], 2),
        )
        status = language.label("Mask aligned" if row["mask_aligned"] else "Misaligned")
        style = "review" if not row["mask_aligned"] else "direct"
        items.append(
            f'<li class="{style}"><strong>{row["id"]} · {dims}</strong>'
            f"<span>{escape(start)}</span><span>{escape(info)}</span>"
            f"<strong>{escape(status)}</strong></li>"
        )
    st.markdown("**View quality and mask alignment**")
    st.html(
        language.Literal('<ol class="fv-label-rows fv-resolution-rows">' + "".join(items) + "</ol>")
    )
    st.caption(
        "Origins use source pixel edges from the top left. "
        "Edge RMS also depends on texture and noise."
    )
    for key, label in (("broad", "Diagonal mark"), ("fine", "Fine line")):
        mark = data["marks"][key]
        st.caption(
            language.message(
                "{} · Retained {} of {} · Outside {} · Lost inside {} · Extra {}",
                language.label(label),
                *(
                    _number(mark[field])
                    for field in (
                        "retained_pixels",
                        "source_pixels",
                        "uncovered_pixels",
                        "lost_in_covered_area",
                        "extra_pixels",
                    )
                ),
            )
        )


def render(root):
    st.markdown("**Image Quality and Resolution Management**")
    st.caption(
        "Generated plate R1 · 2448 × 2050 px · One part, one capture. "
        "The original exceeds the 2.5 MP proposal limit. No physical scale is available."
    )
    mode, selected, shifted = _controls()
    if selected == ():
        st.info("Select at least one tile to inspect coverage and download a report.")
        return
    data, previews = service.inspect(mode, selected=selected, shifted=shifted)
    if mode == geo.HALF:
        st.caption(
            "1224 × 1025 px · One output pixel covers 2 × 2 source pixels. "
            "RGB uses area averaging. The mask uses nearest neighbour. "
            "The detail is enlarged for display."
        )
    elif mode == geo.TILES:
        st.caption("1256 × 1057 px per tile · One output pixel per source pixel. No resizing.")
    _summary(data)
    if mode == geo.HALF and not data["marks"]["fine"]["retained_pixels"]:
        st.caption(
            "The sampling grid is aligned, but the one-pixel line is absent from the reduced mask."
        )
    if mode != geo.ORIGINAL:
        _comparison(data, previews)
    with st.expander("Source overview and original readings", expanded=mode == geo.ORIGINAL):
        source = data["source"]
        with st.container(width=560):
            st.image(
                previews["overview"],
                width="stretch",
                output_format="PNG",
                alt="Generated plate with a diagonal mark and a thin line in the lower right",
                caption="Reduced display preview only. Readings use the full source.",
            )
        st.caption(
            language.message(
                "{} pixels · Brightness {} · Edge RMS {}",
                _number(source["pixels"]),
                _number(source["luma_mean"], 2),
                _number(source["edge_contrast_rms"], 2),
            )
        )
    _readings(data)
    st.caption(
        "The report contains geometry and readings only. No images, masks or study permissions."
    )
    scope = "-".join(view["id"] for view in data["views"])
    st.download_button(
        "Download resolution report (JSON)",
        panel.evidence_download(root, json.dumps(data, indent=2, allow_nan=False).encode()),
        file_name=f"FactoryVision-practice-resolution-{mode}.json",
        mime="application/json",
        key=PREFIX + "download_" + scope + str(shifted),
        on_click="ignore",
    )
