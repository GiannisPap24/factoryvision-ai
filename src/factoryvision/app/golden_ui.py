"""One optional, temporary reference per manual plate inspection session."""

from html import escape

from factoryvision.app import language, surface_difference_ui
from factoryvision.app.localized import st
from factoryvision.inference import golden_reference as golden

STATE = "fv_golden_reference"
PIN = "fv_plate_setup"


def remove():
    st.session_state.pop(STATE, None)
    # A previous observation and its save confirmation cannot cross this change.
    st.session_state.pop("manual_entry_id", None)


def status():
    if STATE in st.session_state:
        st.caption("Golden reference active · This session only. Removal keeps the setup.")
        if st.session_state[STATE].setup.source == "Camera":
            st.caption("Saving ends this camera session. Set a new reference after restarting.")
        st.button("Remove golden reference", on_click=remove, key="fv_remove_reference")


def mismatch():
    profile = st.session_state[STATE].setup
    return language.message(
        "Use the original setup and a {} × {} frame, or remove the golden reference first.",
        profile.width,
        profile.height,
    )


def offer(image, profile, reading, permitted, key):
    with st.expander("Golden reference", icon=":material/filter_center_focus:"):
        st.caption(
            "Use a known good part in the same fixture. Include distinct edges in both directions."
        )
        st.caption(
            "This pins the setup and keeps a small grayscale view in this session only. "
            "Clearing the inspection also removes the reference."
        )
        if reading.flags:
            st.warning("Resolve the image quality warnings before setting a reference.")
            return
        if not permitted:
            st.caption("Confirm image permission first.")
            return
        try:
            x, y, low, high = golden.sampling(profile)
        except ValueError as exc:
            st.warning(str(exc))
            return
        st.caption("Optional change limits. Leave blank to measure without a numeric limit.")
        st.caption(
            language.message(
                "Sampling step · X {} px · Y {} px. Set a shift limit from {} to {} px.",
                *(language.label(f"{v:.2f}") for v in (x, y, low, high)),
            )
        )
        shift = st.number_input("Max shift per axis (px)", low, high, None, key=key + "shift")
        light = st.number_input("Max brightness change", 0.0, 255.0, None, key=key + "light")
        drop = st.number_input("Max edge RMS drop", 0.0, 255.0, None, key=key + "drop")
        limits = golden.Limits(shift, light, drop)
        confirmed = st.checkbox(
            "I verified the reference part, orientation, focus and absence of glare.",
            key=key + "checked" + repr(limits),
        )
        if st.button("Set golden reference", disabled=not confirmed, key=key + "set"):
            try:
                reference = golden.create(
                    image, profile, limits, permitted=permitted, confirmed=confirmed
                )
            except ValueError as exc:
                st.error(str(exc))
                return
            st.session_state[STATE] = reference
            st.session_state[PIN] = profile
            st.session_state.pop("manual_entry_id", None)
            st.rerun()


def evaluate(image, profile, permitted):
    reference = st.session_state.get(STATE)
    if reference and reference.setup == profile and permitted:
        return golden.compare(reference, image, profile)
    return None


def _limits(limits):
    settings = [
        language.label(label) + " " + language.label(f"{value:.2f}")
        for label, value in (
            ("Max shift per axis (px)", limits.shift),
            ("Max brightness change", limits.light),
            ("Max edge RMS drop", limits.drop),
        )
        if value is not None
    ]
    st.caption(" · ".join(settings) if settings else "No numeric change limits set.")


def _signed(value, limit=None):
    shown = f"{value:+.2f}"
    if value != 0 and (
        float(shown) == 0 or (limit is not None and abs(value) > limit == abs(float(shown)))
    ):
        return ("<" if value < 0 else ">") + language.label(shown)
    return language.label(shown)


def _values(baseline, current, limits):
    rows = "".join(
        f'<tr><th scope="row">{label}</th><td>{before:.2f}</td>'
        f"<td>{now:.2f}</td><td>{escape(_signed(golden.change(now, before), limit))}</td></tr>"
        for label, before, now, limit in (
            ("Brightness", baseline.light, current.light, limits.light),
            ("Edge RMS", baseline.edge, current.edge, limits.drop),
            ("Near-white (%)", baseline.bright, current.bright, None),
        )
    )
    st.html(
        '<table class="fv-golden"><caption>Capture comparison</caption>'
        '<thead><tr><th scope="col">Metric</th><th scope="col">Reference</th>'
        '<th scope="col">Now</th><th scope="col">Change</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>"
    )
    st.caption("Current minus reference. Near-white change is in percentage points.")


def _position(reference, offset):
    dx, dy = offset
    step_x, step_y, _, _ = golden.sampling(reference.setup)
    st.markdown(
        language.message(
            "**Estimated shift · X {} px · Y {} px**",
            _signed(dx, reference.limits.shift),
            _signed(dy, reference.limits.shift),
        )
    )
    st.caption(
        language.message(
            "Positive means right or down. Sampling step · X {} px · Y {} px.",
            language.label(f"{step_x:.2f}"),
            language.label(f"{step_y:.2f}"),
        )
    )


def panel(result, permitted):
    """Require a compatible, different view before recording a part with a reference."""
    reference = st.session_state[STATE]
    with st.container(border=True, gap="small"):
        st.subheader("Golden reference", anchor="golden-reference")
        _limits(reference.limits)
        if result is None:
            if permitted:
                st.warning(golden.MISMATCH)
            else:
                st.info("Confirm image permission to compare this frame.")
            return False
        first = reference.sample
        current = result.current
        if first.digest == current.digest:
            st.image(first.preview(), alt="Reference inspection area", width=first.size[0])
            st.info("Same inspection area as the reference. Load a new frame to compare.")
            return False
        with st.container(key="fv-golden-views"):
            for view, label in (
                (first, "Reference inspection area"),
                (current, "Current inspection area"),
            ):
                st.image(view.preview(), caption=label, alt=label, width="stretch")
        if result.offset is not None:
            _position(reference, result.offset)
        for warning in result.warnings:
            st.warning(warning)
        surface_difference_ui.render(result)
        _values(first.reading, current.reading, reference.limits)
        st.caption(
            "Check alignment by eye. A change can come from the part itself. "
            "The case excludes this comparison and the reference."
        )
        return True
