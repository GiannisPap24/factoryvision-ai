"""Opt-in assisted manual workflow for a single flat matte aluminium face."""

from hashlib import sha256

from factoryvision.app import golden_ui, language
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal

PIN = golden_ui.PIN
PREFIX = "manual_entry_plate_"


def _key(*parts):
    return PREFIX + sha256(repr(parts).encode()).hexdigest()


def _forget():
    golden_ui.remove()
    st.session_state.pop(PIN, None)


def _switch():
    _forget()
    for key in list(st.session_state):
        if key.startswith("manual_entry_"):
            st.session_state.pop(key, None)


def select():
    if st.session_state["manual_group"] != "MetalParts":
        return False
    options = ("Standard manual", metal.PROFILE)
    choice = st.selectbox(
        "Surface profile",
        options,
        index=int(PIN in st.session_state),
        key="fv_plate_mode",
        on_change=_switch,
    )
    if choice != metal.PROFILE:
        return False
    st.caption("Metal Surface Inspection · Fixed overhead camera, one stationary part.")
    return True


def _limits(key, base):
    def decimal(value):
        return None if value is None else float(value)

    st.caption("Optional limits for this bench only. Empty fields apply no limit.")
    st.caption("Use up to two decimal places. Brightness and edge RMS range from 0 to 255.")
    a, b = st.columns(2)
    low = a.number_input("Min brightness", 0.0, 255.0, decimal(base.min_light), key=key + "low")
    high = b.number_input("Max brightness", 0.0, 255.0, decimal(base.max_light), key=key + "high")
    edge = a.number_input("Min edge RMS", 0.0, 255.0, decimal(base.min_edge), key=key + "edge")
    bright = b.number_input(
        "Max near-white (%)", 0.0, 100.0, decimal(base.max_bright), key=key + "bright"
    )
    return low, high, edge, bright


def setup(image):
    source = st.session_state["inspect_source"]
    pinned = st.session_state.get(PIN)
    with st.expander("Station setup", icon=":material/tune:"):
        st.caption(
            "Set the required area separately from the crop. Keep the fixture and light fixed."
        )
        upload = st.file_uploader(
            "Load setup JSON", type=["json"], key=PREFIX + "load", max_upload_size=1
        )
        if pinned and golden_ui.STATE not in st.session_state:
            st.button("Forget pinned setup", key=PREFIX + "forget", on_click=_forget)
        try:
            base = metal.load(upload.getvalue()) if upload is not None else pinned
            if base is None:
                base = metal.Setup(source, *image.size)
            if (source, *image.size) != (base.source, base.width, base.height):
                if golden_ui.STATE in st.session_state:
                    st.error(golden_ui.mismatch())
                    return None
                raise ValueError(
                    "Source or dimensions differ. Remove the file or forget the pinned setup."
                )
            if upload is not None:
                st.caption("Check the origin and settings before using this file.")
            key = _key(base, upload is not None)
            x = st.slider("Inspection area X (%)", 0, 100, base.roi[::2], key=key + "x")
            y = st.slider("Inspection area Y (%)", 0, 100, base.roi[1::2], key=key + "y")
            angle = st.number_input(
                "Light angle above the plate (°)", 0, 90, base.angle, key=key + "angle"
            )
            profile = metal.Setup(
                source, *image.size, (x[0], y[0], x[1], y[1]), angle, *_limits(key, base)
            )
            payload = profile.encode()
        except ValueError as exc:
            st.error(str(exc))
            return None
        if (
            pinned != profile
            and golden_ui.STATE not in st.session_state
            and st.button("Pin setup for next part", key=PREFIX + "pin")
        ):
            st.session_state[PIN] = profile
            st.rerun()
        if access.can("export"):
            st.download_button(
                "Save setup JSON",
                access.download(payload),
                file_name="metal-surface-setup.json",
                mime="application/json",
                on_click="ignore",
                icon=":material/download:",
            )
            st.caption("Settings only. No image, observation or account information.")
    if pinned == profile:
        st.caption("Setup pinned for matching frames in this session.")
    elif pinned and golden_ui.STATE not in st.session_state:
        st.warning(
            "Current settings differ from the pin. Pin again to keep them for the next part."
        )
    return profile


def _region(profile):
    x, y, r, b = profile.roi
    return language.message("Inspection area · X {}–{}% · Y {}–{}%", x, r, y, b)


def _summary(profile):
    limits = [
        language.label(label) + " " + language.label(f"{value:.2f}")
        for label, value in (
            ("Min brightness", profile.min_light),
            ("Max brightness", profile.max_light),
            ("Min edge RMS", profile.min_edge),
            ("Max near-white (%)", profile.max_bright),
        )
        if value is not None
    ]
    st.caption(" · ".join(limits) if limits else "No numeric limits set. Check the view manually.")


def _display(value, low=None, high=None):
    # Keep the direction visible when rounding lands on the configured limit.
    rounded = round(value, 2)
    if low is not None and value < low == rounded:
        return f"&lt;{rounded:.2f}"
    if high is not None and value > high == rounded or value > 0 == rounded:
        return f"&gt;{rounded:.2f}"
    return f"{rounded:.2f}"


def quality(image, profile, result=None):
    reading = result.current.reading if result else metal.measure(image, profile)
    st.subheader("Image quality")
    st.caption(_region(profile))
    cells = "".join(
        f"<div><dt>{label}</dt><dd>{value}{unit}</dd></div>"
        for label, value, unit in (
            ("Brightness", _display(reading.light, profile.min_light, profile.max_light), ""),
            ("Edge RMS", _display(reading.edge, profile.min_edge), ""),
            ("Near-white area", _display(reading.bright, high=profile.max_bright), "%"),
        )
    )
    st.html(f'<dl class="fv-readings">{cells}</dl>')
    _summary(profile)
    if reading.flags:
        st.warning("Unable to assess")
        for flag in reading.flags:
            st.write(flag)
    elif reading.bright:
        st.info("Near-white pixels detected. Check for reflections before continuing.")
    st.caption("Edge RMS depends on texture and focus. Luma 250–255 may indicate glare.")
    return reading


def reference(image, profile, reading, permitted):
    key = _key(st.session_state["manual_entry_id"], profile, "reference")
    golden_ui.offer(image, profile, reading, permitted, key)


def observe(profile, reading, box, *, drift=False):
    key = _key(st.session_state["manual_entry_id"], profile, box, drift)
    blocked = bool(reading.flags) or drift
    identified = st.checkbox("I verified the part and its orientation.", key=key + "part")
    visible = st.checkbox(
        "The entire area is in focus and visible without glare.",
        key=key + "view",
        disabled=blocked,
    )
    usable = not blocked and visible
    if not usable:
        st.caption("Only an unresolved observation can be recorded until the view is usable.")
    outcome = st.selectbox(
        "Manual outcome",
        metal.OUTCOMES if usable else (metal.UNABLE,),
        key=key + str(usable) + "out",
        index=None,
        placeholder="Choose an observation",
    )
    if not identified or not outcome:
        return None, None
    if outcome == metal.NEGATIVE:
        defect = st.selectbox(
            "Check for other defects",
            [d for d in store.DEFECTS if d not in ("Scratch", store.UNCERTAIN)],
            index=None,
            placeholder="Choose an observation",
            key=key + "other",
        )
        if not defect:
            return None, None
    elif outcome == metal.UNABLE:
        concern = st.checkbox(
            "A possible scratch is visible in the selected crop.", key=key + "concern"
        )
        defect = "Scratch" if concern else store.UNCERTAIN
    else:
        defect = "Scratch"
    first = store.Observation(defect, "None" if defect == store.CLEAR else "Undetermined")
    assessment = metal.Assessment(profile, outcome, reading.flags)
    if defect == "Scratch":
        try:
            assessment.validate(
                (profile.width, profile.height), profile.source, "MetalParts", first, box
            )
        except ValueError:
            st.warning("Place the scratch crop inside the inspection area.")
            return None, None
    if defect != store.CLEAR:
        st.info("Human review required. Follow the site procedure if a supervisor is unavailable.")
    st.caption("Human observation only. No automatic release or rejection.")
    return first, assessment


def details(surface):
    st.markdown("**Metal Surface Inspection**")
    st.write(surface.outcome)
    st.caption(_region(surface.setup))
    _summary(surface.setup)
    if surface.setup.angle is not None:
        st.caption(language.message("Light angle · {}°", surface.setup.angle))
    for flag in surface.flags:
        st.warning(flag)
    st.caption("Original manual outcome. The crop may show only part of the inspection area.")
