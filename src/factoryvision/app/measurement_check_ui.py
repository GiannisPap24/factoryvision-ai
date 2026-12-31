"""Temporary reference checks, isolated from observations and the manual case store."""

from dataclasses import dataclass, replace
from hashlib import sha256
from uuid import uuid4

from factoryvision.app import annotation_ui, golden_ui, language, measurement_ui, metal_surface_ui
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store
from factoryvision.inference import measurement_check as checks
from factoryvision.inference.surface_measurement import micrometres

STATE = "manual_entry_repeatability"


@dataclass(frozen=True)
class Session:
    binding: tuple
    prefix: str
    check: checks.Check | None = None
    choosing: bool = True


def _advance(session):
    st.session_state[STATE] = session
    st.rerun()


def _mm(n):
    if 0 < abs(n) < 0.0005:
        return "≈ " + language.label("0.000")
    return language.label(f"{n:.3f}")


def _results(check, mark, number):
    summary = check.summary(mark)
    st.markdown(
        language.message("**Mark {} · Known length {} mm**", number, _mm(mark.nominal_um / 1000))
    )
    measurement_ui.metric_row(
        ("Mean (mm)", _mm(summary.mean_mm)),
        ("Mean error (mm)", _mm(summary.mean_error_mm)),
        ("Range (mm)", _mm(summary.range_mm)),
    )
    st.write(
        language.message(
            "Largest absolute error {} mm · Sample SD {} mm",
            _mm(summary.max_abs_error_mm),
            _mm(summary.sample_sd_mm),
        )
    )
    st.caption(
        language.message(
            "Largest gap between midpoints {} mm. Compare positions and directions to check "
            "the same mark was traced.",
            _mm(summary.max_midpoint_gap_mm),
        )
    )
    with st.expander(language.message("Show three readings · Mark {}", number)):
        for i, s in enumerate(mark.samples, 1):
            st.write(
                language.message(
                    "Reading {} · {} mm · Error {} mm · {} px",
                    i,
                    _mm(s.length_mm),
                    _mm(s.length_mm - mark.nominal_um / 1000),
                    language.label(f"{s.length_px:.2f}"),
                )
            )
            st.caption(
                language.message(
                    "Axis {}° · Midpoint in the inspection area X {}% · Y {}%",
                    language.label(f"{round(s.axis_deg, 1) % 180:.1f}"),
                    language.label(f"{s.mid_x_pct:.1f}"),
                    language.label(f"{s.mid_y_pct:.1f}"),
                )
            )


def _report(session):
    check = session.check
    st.subheader("Repeatability results", anchor="check-results")
    st.caption("Each number identifies a series. Distinct physical marks are not verified.")
    if check.discarded:
        st.caption(language.message("Discarded incomplete series · {}", check.discarded))
    st.caption(
        "Error is measured minus known length. Range is the longest minus the shortest reading. "
        "Small spread alone does not establish accuracy."
    )
    for n in range(len(check.marks), 0, -1):
        with st.container(border=True, gap="small"):
            _results(check, check.marks[n - 1], n)
    if access.can("export"):
        st.download_button(
            "Download measurement check JSON",
            access.download(check.encode()),
            file_name="measurement-check.json",
            mime="application/json",
            on_click="ignore",
            icon=":material/download:",
        )
        st.caption("Includes geometry and measurements. Protect the file. No images or accounts.")


def _choose(session, image, setup, draw, controls, preview):
    number = len(session.check.marks) + 1 if session.check else 1
    prefix = session.prefix + str(number)
    with preview:
        st.subheader("Select a reference mark", anchor="check-mark")
        st.caption(
            "Enclose one straight mark inside the inspection area. Leave room at both ends. "
            "Use the same crop size you would use for a part."
        )
        box = draw(image, prefix, setup)
        try:
            crop = manual_store.region(image, box)
        except manual_store.ManualError as exc:
            st.warning(str(exc))
            return
        st.image(crop, alt="Reference mark crop", output_format="PNG", width=min(256, crop.width))
        st.caption(language.message("Check crop · {} × {} px", *crop.size))
    with controls:
        if not session.check:
            st.markdown("**1 · Verify the scale**")
            scale = measurement_ui.calibration(prefix, setup, session.binding, checking=True)
            if not scale:
                return
            check = checks.Check(setup, scale)
        else:
            check = session.check
        st.markdown(language.message("**2 · Independent mark {}**", number))
        st.markdown("[Select a reference mark](#check-mark)")
        nominal = st.text_input("Known length (mm)", key=prefix + "known")
        if not nominal:
            return
        try:
            micrometres(nominal)
        except ValueError:
            st.warning("Use a positive length up to 1000000 mm with at most three decimals.")
            return
        confirmed = st.checkbox(
            "This mark is in focus, free of glare and independent of both scale spans. "
            "I verified its length separately.",
            key=prefix + sha256(repr((box, check.scale, nominal)).encode()).hexdigest(),
        )
        if st.button("Start three readings", key=prefix + "begin", disabled=not confirmed):
            try:
                new = check.start(box, crop.size, nominal, confirmed=confirmed)
            except ValueError:
                st.warning(
                    "Use a wider crop inside the inspection area. Leave room for two "
                    "distinct interior points."
                )
            else:
                _advance(replace(session, check=new, choosing=False))


def _collect(session, image, prior_line):
    check = session.check
    current = check.current
    index = len(current.samples) + 1
    token = session.prefix + f"_{len(check.marks)}_{index}"
    st.markdown(language.message("**Mark {} · Reading {} of 3**", len(check.marks) + 1, index))
    st.caption(
        "Mark the same two ends from scratch each time. Earlier lines and lengths stay "
        "hidden until the third reading."
    )
    crop = manual_store.region(image, current.box)
    line = annotation_ui.edit(crop, None, token, prior_line)
    if line is None:
        return
    try:
        updated = check.record(line.points)
    except ValueError as exc:
        st.warning(str(exc))
        return
    if st.button(
        "Record reading", key=token + st.session_state[annotation_ui.DRAFT][1], type="primary"
    ):
        _advance(replace(session, check=updated))


def render(image, setup, key, permitted, controls, preview, draw, prior, prior_line):
    with preview:
        reading = metal_surface_ui.quality(image, setup)
    with controls:
        st.subheader("Measurement check")
        st.caption(
            "One image, one operator, three readings per mark. No case is created. "
            "Changing the setup, image, permission or mode clears this check."
        )
        if golden_ui.STATE in st.session_state:
            st.warning("Remove the golden reference before checking an independent standard.")
            return
        if not permitted or reading.flags:
            st.info("Confirm image permission and resolve image quality warnings before measuring.")
            return
        binding = (key, setup)
        session = (
            prior
            if prior and prior.binding == binding
            else Session(binding, "manual_entry_check_" + uuid4().hex)
        )
        st.session_state[STATE] = session
        check = session.check
        if check:
            measurement_ui.show_spans(check.scale)
            if check.current:
                st.markdown("[Mark both ends](#line-annotation)")
                if st.button(
                    "Discard current mark",
                    help="Keep the scale and completed series. Count this cancellation.",
                ):
                    _advance(
                        Session(
                            binding,
                            "manual_entry_check_" + uuid4().hex,
                            check.discard(),
                            choosing=not check.marks,
                        )
                    )
            elif not session.choosing:
                st.markdown("[Repeatability results](#check-results)")
                if len(check.marks) < checks.MAX_MARKS and st.button("Check another mark"):
                    _advance(replace(session, choosing=True))
            if st.button("Restart check", help="Discard all marks and the scale for this check."):
                st.session_state.pop(STATE, None)
                st.rerun()
        st.caption(
            "Run a separate check per person and image. This measures repeated marking only. "
            "It cannot certify the station."
        )
    if session.choosing:
        _choose(session, image, setup, draw, controls, preview)
        if check and check.marks and controls.button("Return to results"):
            _advance(replace(session, choosing=False, prefix="manual_entry_check_" + uuid4().hex))
    elif check.current:
        with preview:
            _collect(session, image, prior_line)
    else:
        with preview:
            _report(session)
