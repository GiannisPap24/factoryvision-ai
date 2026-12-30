"""An opt-in guide on validated Inspect frames. No automatic release decisions."""

from hashlib import sha256

from PIL import ImageDraw

from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import shift_check as shift


def _key(*values):
    return "fv_shift_" + sha256(repr(values).encode()).hexdigest()


def _outline(image, box):
    scale = min(1.0, 520 / max(image.size))
    with image.resize(tuple(max(1, round(n * scale)) for n in image.size)) as view:
        draw = ImageDraw.Draw(view)
        x, y, r, b = (round(v * k / 100) for v, k in zip(box, view.size * 2, strict=True))
        draw.rectangle((x, y, r, b), outline="black", width=4)
        draw.rectangle((x, y, r, b), outline="#ffdc58", width=2)
        with st.container(key="fv-marked-region"):
            st.image(
                view,
                caption=f"Target · X {box[0]}–{box[2]}% · Y {box[1]}–{box[3]}%",
                alt="Target rectangle defined by the position sliders",
                width="stretch",
            )


def _values(row):
    return row.brightness, row.edge, row.background, row.spread, *row.placement


def _results(current, baseline):
    now = current.reference
    headings = (
        "Part light",
        "Edge RMS",
        "Background",
        "Background SD",
        "Centre X",
        "Centre Y",
        "Width",
        "Height",
    )
    columns = {"Current": _values(now)}
    sources = []
    if baseline:
        sources.append(("Reference", baseline.reference))
        if baseline.previous:
            sources.append(("Previous", baseline.previous))
    for label, reading in sources:
        columns["Δ " + label] = tuple(
            a - b for a, b in zip(_values(now), _values(reading), strict=True)
        )
    rows = []
    for n, name in enumerate(headings):
        row = {"Reading": name}
        for label, values in columns.items():
            row[label] = f"{values[n]:.2f}" if label == "Current" else f"{values[n]:+.2f}"
        rows.append(row)
    st.table(rows)
    st.caption(
        "Δ is current minus the indicated reading. Light and background use luma (0–255). "
        "SD measures background variation. Edge RMS is affected by focus, texture and noise. "
        "Position and size use frame percentages. Their changes are percentage points."
    )
    for label, reading in [("Current", now), *sources]:
        st.write(
            f"{label} · Shift {reading.shift} · Exposure {reading.exposure} · Focus {reading.focus}"
        )
    settings = [(now.exposure, now.focus), *((r.exposure, r.focus) for _, r in sources)]
    if any("Unknown" in pair for pair in settings):
        st.warning("Unknown camera settings. Check the original setup before interpreting changes.")
    if len(set(settings)) > 1:
        st.warning("Reported modes differ. Review exposure and focus before comparing shifts.")
    if any("Automatic" in pair for pair in settings):
        st.caption("Automatic settings can change between frames, even in the same mode.")
    if baseline and not baseline.previous:
        st.caption("First comparison · The reference was the preceding shift. No later check yet.")


def _guide(image, category):
    st.caption(
        "Use the approved part in its fixture. Keep hands and personal details out of frame."
    )
    source = st.session_state["inspect_source"]
    st.write(f"{source} · {image.width} × {image.height} px · {category}")
    allowed = access.can("export")
    baseline = None
    if (
        not allowed
        or st.radio(
            "Shift check",
            ["Compare with card", "Start a reference"],
            horizontal=True,
            key="fv_shift_action",
        )
        == "Compare with card"
    ):
        upload = st.file_uploader(
            "Previous shift card", type=["json"], key="fv_shift_in", max_upload_size=1
        )
        if upload is None:
            st.caption("Ask the supervisor for the latest private card from this setup.")
            return
        try:
            baseline = shift.load(upload.getvalue())
        except ValueError as exc:
            st.error(str(exc))
            return
        last = baseline.previous or baseline.reference
        st.caption(f"Reference shift {baseline.reference.shift} · Latest shift {last.shift}")
        if not st.checkbox(
            "I checked the card's origin and the approved physical reference part.",
            key=_key("provenance", baseline, st.session_state.get("input_digest")),
        ):
            return
    else:
        st.caption("Create a reference only after approving this part, fixture and setup.")
    first, second = st.columns(2)
    setup = first.number_input(
        "Setup number", 1, shift.MAX_SEQUENCE, value=None, step=1, key="fv_shift_setup"
    )
    number = second.number_input(
        "Shift sequence", 1, shift.MAX_SEQUENCE, value=None, step=1, key="fv_shift_number"
    )
    st.caption("Use the assigned setup number and increase the sequence by one each shift.")
    if setup is None or number is None:
        return
    key = _key(st.session_state.get("input_digest"), baseline, category, source, setup, number)
    st.markdown("**Mark the full reference part**")
    st.caption("Include its outer edges. Everything outside the rectangle counts as background.")
    left, right = st.columns(2)
    x = left.slider("Horizontal extent (%)", 1, 99, (20, 80), key=key + "x")
    y = right.slider("Vertical extent (%)", 1, 99, (20, 80), key=key + "y")
    if min(x[1] - x[0], y[1] - y[0]) < 5:
        st.info("Include at least 5% of the frame on each axis.")
        return
    box = x[0], y[0], x[1], y[1]
    _outline(image, box)
    st.caption("Report modes only if known for this capture. No device settings are changed.")
    left, right = st.columns(2)
    exposure = left.selectbox("Exposure mode", shift.MODES, key=key + "exposure")
    focus = right.selectbox("Focus mode", shift.MODES, key=key + "focus")
    current = shift.measure(image, category, source, setup, number, box, exposure, focus)
    try:
        updated = baseline.advance(current) if baseline else current
    except ValueError as exc:
        st.warning(str(exc))
        return
    _results(current, baseline)
    st.caption(
        "Review differences at the station. No pass threshold or automatic correction. "
        "This check never authorizes production."
    )
    if not allowed:
        st.caption("A supervisor can issue the next card.")
        return
    st.caption(
        "The private card includes setup number, shift numbers, source, category, "
        "dimensions, rectangle, readings and reported modes. No image or account ID."
    )
    message = (
        "I reviewed the comparison and may issue this shift card."
        if baseline
        else "I approve this reference part and setup and may retain these readings."
    )
    message += " I may use this frame and confirm it is outside official test sets."
    if st.checkbox(message, key=_key(key, current, st.session_state.get("manual_entry_id"))):
        st.download_button(
            "Download shift card",
            access.download(shift.issue(updated, approved=True)),
            file_name="shift-card.json",
            mime="application/json",
            on_click="ignore",
        )


def render(image, category):
    if min(image.size) < 64:
        return
    if st.toggle("Pre-shift check", key="fv_shift_open"):
        with st.container(border=True, gap="small"):
            _guide(image, category)


def clear():
    for key in list(st.session_state):
        if key.startswith("fv_shift_"):
            st.session_state.pop(key, None)
