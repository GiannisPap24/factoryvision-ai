"""One reversible, interactive line in retained-crop coordinates."""

from base64 import b64encode
from importlib.resources import files
from io import BytesIO
from uuid import uuid4

from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import surface_annotation as lines

DRAFT = "manual_entry_line_draft"

_CANVAS = st.components.v2.component(
    "surface_line",
    html="""
    <div class="line-frame">
      <img alt="" draggable="false">
      <svg aria-hidden="true" preserveAspectRatio="none">
        <polyline stroke="#101827" stroke-width="5" vector-effect="non-scaling-stroke"/>
        <polyline stroke="#ffdb48" stroke-width="2.5" vector-effect="non-scaling-stroke"/>
      </svg>
      <span class="start" hidden></span><span class="end" hidden></span>
      <span class="cursor" hidden></span>
    </div>
    <output aria-live="polite"></output>""",
    css="""
    .line-frame {position:relative;max-width:100%;margin:5px auto;user-select:none;
                 background:#141724;overflow:hidden}
    .line-frame[role=button] {cursor:crosshair;touch-action:pinch-zoom}
    .line-frame:focus-visible {outline:3px solid var(--fv-focusLight,#2466ca);outline-offset:2px}
    .line-frame > * {position:absolute;pointer-events:none}
    img,svg {inset:0;width:100%;height:100%}
    img {image-rendering:pixelated}
    polyline {fill:none;stroke-linecap:round;stroke-linejoin:round}
    span {transform:translate(-50%,-50%);width:7px;height:7px;background:#ffdb48;
          border:2px solid #101827;border-radius:50%}
    .start {border-radius:1px}
    .cursor {width:15px;height:15px;background:transparent;
             box-shadow:inset 0 0 0 2px white,0 0 0 1px white}
    output {display:block;text-align:center;font:normal .94rem/1.5 system-ui;
            color:var(--fv-muted,#424858);font-variant-numeric:tabular-nums}""",
    js=files("factoryvision.app").joinpath("surface_line.mjs").read_text(encoding="utf-8"),
)


def _canvas(crop, points, key, revision=None, limit=lines.MAX_POINTS):
    data = BytesIO()
    crop.save(data, format="PNG")
    event = _CANVAS(
        data={
            "preview": b64encode(data.getvalue()).decode("ascii"),
            "width": crop.width,
            "height": crop.height,
            "points": points,
            "greek": language.greek(),
            "editable": revision is not None,
            "revision": revision,
            "limit": limit,
        },
        key=key,
        on_edit_change=lambda: None,
    )
    return event.edit


def _describe(points, defect, size):
    if defect is None:
        st.caption(language.message("Reference crop {} × {} px · {} / 2", *size, len(points)))
    elif len(points) == 1:
        st.caption(
            language.message(
                "Finding · {} · Crop {} × {} px · 1 point", language.label(defect), *size
            )
        )
    else:
        st.caption(
            language.message(
                "Finding · {} · Crop {} × {} px · {} points",
                language.label(defect),
                *size,
                len(points),
            )
        )
    if points:
        with st.expander("Line coordinates"):
            st.caption("Pixels from the top left, starting at zero. X increases right and Y down.")
            st.markdown("\n".join(f"{n}. X {x} · Y {y}" for n, (x, y) in enumerate(points, 1)))


def _append(event, revision, points, size):
    """Treat component payloads as untrusted. Never accept incoming case or image data."""
    # Streamlit wraps nested mappings in AttributeDictionary on attribute access.
    if not isinstance(event, dict) or set(event) != {"revision", "extra"}:
        raise ValueError(lines.INVALID)
    if event["revision"] != revision:
        return points
    extra = event["extra"]
    if (
        type(extra) is not list
        or not 1 <= len(extra) <= (1 if points else 2)
        or any(type(p) is not list or len(p) != 2 for p in extra)
    ):
        raise ValueError(lines.INVALID)
    updated = points + tuple(tuple(p) for p in extra)
    lines.check_points(updated, size, draft=True)
    return updated


def _buttons(points, crop, prefix, limit):
    with st.container(horizontal=True, gap="small"):
        undo = st.button("Undo last point", disabled=not points, key=prefix + "undo")
        clear = st.button("Clear line", disabled=not points, key=prefix + "clear")
    with st.expander("Enter exact coordinates"):
        st.caption("Pixels from the top left, starting at zero. X increases right and Y down.")
        a, b = st.columns(2)
        x = a.number_input("Point X (px)", 0, crop.width - 1, 0, key=prefix + "x")
        y = b.number_input("Point Y (px)", 0, crop.height - 1, 0, key=prefix + "y")
        with st.container(horizontal=True, gap="small"):
            add = st.button("Add point", disabled=len(points) >= limit, key=prefix + "add")
            replace = st.button("Replace last point", disabled=not points, key=prefix + "replace")
    if clear:
        return ()
    if undo:
        return points[:-1]
    if add:
        return (*points, (x, y))
    if replace:
        return (*points[:-1], (x, y))
    return points


def edit(crop, defect, token, prior, *, draft_key=DRAFT, anchor="line-annotation"):
    limit = 2 if defect is None else lines.MAX_POINTS
    prefix = "manual_entry_line_" + token
    if not prior or prior[0] != token:
        prior = (token, uuid4().hex, ())
    _, revision, points = prior
    st.session_state[draft_key] = prior
    with st.container(border=True, gap="small"):
        st.subheader("Mark both ends" if defect is None else "Line annotation", anchor=anchor)
        st.caption(
            "Drag between the two ends of the same straight mark. Or use the arrow keys and "
            "Enter twice. Keep both points away from the crop edge."
            if defect is None
            else "Drag the first segment or tap successive points on the enlarged crop. "
            "Use 2–32 distinct points. Arrow keys move one pixel and Enter adds a point."
        )
        event = _canvas(crop, points, prefix + "canvas", revision, limit)
        try:
            updated = _append(event, revision, points, crop.size) if event is not None else points
            if updated == points:
                updated = _buttons(points, crop, prefix, limit)
            lines.check_points(updated, crop.size, draft=True)
            if len(updated) > limit:
                raise ValueError(lines.INVALID)
        except ValueError:
            st.warning("Line unchanged. Use distinct points inside the crop.")
        else:
            if updated != points:
                st.session_state[draft_key] = (token, uuid4().hex, updated)
                st.rerun()
        _describe(points, defect, crop.size)
    return lines.Annotation(points) if len(points) >= 2 else None


def saved(case, image, *, selected=0):
    entry = case.findings[selected]
    line = entry.line
    token = case.version if not selected else f"{case.version}_{selected}"
    st.markdown("**Saved line annotation**")
    _describe(line.points, entry.defect, image.size)
    if st.toggle("Show marked crop", value=True, key="show_line_" + token):
        _canvas(image, line.points, "saved_line_" + token)
    st.caption("Human annotation on the retained crop. The original pixels are unchanged.")
    if line.verdict:
        st.write(line.verdict)
        st.caption("The reviewer assessed the location separately from the finding type.")


def location(case):
    return st.selectbox(
        "Line location",
        lines.VERDICTS,
        index=None,
        placeholder="Compare the line with the saved crop",
        key="line_location_" + case.version,
        help="Review the location separately from the type. The original line is preserved.",
    )
