"""One manual trace in source pixels, with optional operator-attested planar scale."""

from dataclasses import replace
from hashlib import sha256
from html import escape

from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import manual_store, metal_surface
from factoryvision.inference import surface_measurement as measure


def _key(*values):
    return "manual_entry_measure_" + sha256(repr(values).encode()).hexdigest()


def _number(value, places=2):
    return language.label(f"{value:.{places}f}")


def _distance(value):
    return "<" + _number(0.001, 3) if value < 0.001 else _number(value, 3)


def _metrics(dimensions, unit):
    # Round the undirected axis into [0, 180) even very close to the horizontal.
    angle = _number(round(dimensions.angle, 1) % 180, 1)
    fmt = _distance if unit == "mm" else _number
    a, b = fmt(dimensions.length), fmt(dimensions.chord)
    metric_row(
        (f"Traced length ({unit})", a),
        (f"End to end ({unit})", b),
        ("Axis (°)", angle),
    )


def metric_row(*items):
    cells = "".join(
        f"<div><dt>{escape(language.label(label))}</dt><dd>{escape(value)}</dd></div>"
        for label, value in items
    )
    # A translated 10,865 must not pass through the thousands separator formatter again.
    st.html(
        language.Literal(
            f'<div class="fv-trace-metrics"><dl class="fv-readings">{cells}</dl></div>'
        )
    )


def _readings(line, size, box, surface, *, anchor="trace-measurements"):
    frame = surface.setup.width, surface.setup.height
    bounds = manual_store.coordinates(frame, box)
    result = measure.measure(line, size, bounds, surface)
    st.subheader("Trace measurements", anchor=anchor)
    _metrics(result.pixels, "px")
    st.write(
        language.message(
            "Halfway along the trace in the inspection area · X {}% · Y {}%",
            *(_number(p, 1) for p in result.position),
        )
    )
    st.caption(
        "Original image pixels. The axis joins the ends, clockwise from the right, from 0° to "
        "below 180°."
    )
    if result.edge:
        st.warning("The line touches a crop edge. Part of the mark may be missing.")
    with st.expander("Position in original image"):
        st.caption(
            language.message(
                "Image {} × {} px · Crop before resizing {} × {} px",
                *frame,
                bounds[2] - bounds[0],
                bounds[3] - bounds[1],
            )
        )
        st.write(language.message("Start · X {} · Y {} px", *map(_number, result.start)))
        st.write(language.message("End · X {} · Y {} px", *map(_number, result.end)))
        st.caption(
            "The top left pixel centre is (0, 0). X increases right and Y down. Resizing limits "
            "precision."
        )
    return result


def _axis(horizontal, side, prefix):
    px, mm = st.columns(2)
    span = px.number_input(
        "Horizontal span (px)" if horizontal else "Vertical span (px)",
        1,
        side - 1,
        None,
        step=1,
        key=prefix + "span",
    )
    distance = mm.text_input(
        "Horizontal distance (mm)" if horizontal else "Vertical distance (mm)",
        key=prefix + "length",
    )
    return span, distance


def calibration(prefix, setup, revision, *, checking=False):
    st.caption(
        "Use independently verified horizontal and vertical spans in the original image, on the "
        "same flat plane. Use a decimal point or comma and no thousands separators."
    )
    x, dx = _axis(True, setup.width, prefix + "x")
    y, dy = _axis(False, setup.height, prefix + "y")
    if x is None or y is None or not dx or not dy:
        st.caption(
            "Fill all four reference values and confirm them."
            if checking
            else "Fill all four reference values and confirm them, or turn off "
            "physical calibration."
        )
        return None
    try:
        scale = measure.Scale(x, measure.micrometres(dx), y, measure.micrometres(dy), verified=True)
        scale.factors((setup.width, setup.height))
    except ValueError:
        st.warning(
            "Use positive distances with up to three decimals and spans within the original image."
        )
        return None
    st.caption(
        "Use only a perpendicular view or a validated rectified image. If the axes are skewed "
        "or the scale varies along the mark, keep pixels only."
    )
    if st.checkbox(
        "I verified a perpendicular or rectified view with uniform scale on both axes across "
        "the entire check area using a physical standard in the same plane."
        if checking
        else "I verified a perpendicular or rectified view and uniform scale on both axes across "
        "this entire trace using a physical standard in the same plane.",
        key=_key(prefix, scale, revision, "verified"),
    ):
        return scale
    if not checking:
        st.caption("Confirm the physical reference or turn off calibration to keep pixels only.")
    return None


def _physical(scale, dimensions):
    st.markdown("**Estimated size on the plane**")
    _metrics(dimensions, "mm")
    show_spans(scale)
    st.caption(
        "Applies only to this capture. Perspective and lens distortion are uncorrected. No "
        "depth estimate."
    )


def show_spans(scale):
    st.caption(
        language.message(
            "Operator-verified spans · X {} px = {} mm · Y {} px = {} mm",
            scale.x_px,
            _number(scale.x_um / 1000, 3),
            scale.y_px,
            _number(scale.y_um / 1000, 3),
        )
    )


def _grade(prefix):
    st.caption(
        "Leave this off without approved criteria. The initial observation and the supervisor’s "
        "review stay separate."
    )
    basis = st.selectbox(
        "Assessment basis",
        measure.BASES,
        index=None,
        key=prefix + "basis",
        placeholder="Choose the applicable reference",
    )
    level = st.selectbox(
        "Provisional line severity",
        measure.GRADES,
        index=None,
        key=prefix + "level",
        placeholder="Choose a severity",
    )
    if (
        basis
        and level
        and st.checkbox(
            "I am authorized and applied the approved criteria to this specific mark.",
            key=_key(prefix, basis, level, "confirmed"),
        )
    ):
        return measure.Grade(level, basis, confirmed=True)
    st.caption("Complete and confirm the assessment or turn it off to leave severity undetermined.")
    return None


def edit(line, size, box, surface, binding, revision, *, mapped=False):
    with st.container(border=True, gap="small"):
        _readings(
            line,
            size,
            box,
            surface,
            anchor="mapped-measurements" if mapped else "trace-measurements",
        )
        if surface.outcome == metal_surface.UNABLE:
            st.info(
                "View unresolved. Only the pixel trace is available. Severity stays undetermined."
            )
            return line
        prefix = _key(binding)
        scale = grade = None
        if mapped:
            scale = line.scale
            if scale and not st.checkbox(
                "I verified that both physical scales also apply across this entire finding.",
                key=_key(binding, revision, scale, "extend"),
            ):
                return None
        elif st.toggle("Use physical calibration", key=prefix + "use"):
            scale = calibration(prefix, surface.setup, revision)
            if scale is None:
                return None
            line = replace(line, scale=scale)
        if scale:
            frame = surface.setup.width, surface.setup.height
            bounds = manual_store.coordinates(frame, box)
            _physical(scale, measure.measure(line, size, bounds, surface).millimetres)
        else:
            st.caption("Pixels only. The golden reference does not establish a physical scale.")
        st.markdown("**Human severity assessment**")
        st.caption(
            "Length alone cannot establish severity. This assessment never releases or rejects "
            "a part."
        )
        if st.toggle("Record a provisional severity", key=prefix + "rate"):
            grade = _grade(_key(binding, revision, scale))
            if grade is None:
                return None
        else:
            st.caption("Line severity · Undetermined")
        return replace(line, grade=grade)


def saved(case, *, selected=0, size=None):
    line = case.annotation if not selected else case.additional[selected - 1].line
    box = case.box if not selected else case.additional[selected - 1].box
    with st.container(border=True, gap="small"):
        result = _readings(line, size or case.crop_size, box, case.surface)
        if line.scale:
            _physical(line.scale, result.millimetres)
        else:
            st.caption("Pixels only. No verified physical scale was saved for this capture.")
        st.markdown("**Human severity assessment**")
        if line.grade:
            st.write(
                language.message(
                    "Provisional line severity · {} · {}",
                    language.label(line.grade.level),
                    language.label(line.grade.basis),
                )
            )
            st.caption(
                "The original observation stays separate. This provisional assessment expires "
                "with the crop."
            )
            if case.second and not selected:
                if case.second.defect != case.first.defect or line.verdict != "Location matches":
                    st.warning(
                        "Type or location unconfirmed. Do not compare severity ratings. Refer "
                        "for human review."
                    )
                elif case.second.severity == "Undetermined":
                    st.caption("The supervisor left severity undetermined.")
                elif case.second.severity != line.grade.level:
                    st.warning("The severity ratings differ. Refer for human review.")
                else:
                    st.caption(
                        "The severity ratings agree. Final disposition still requires an "
                        "authorized person."
                    )
        else:
            st.caption("Line severity · Undetermined")
