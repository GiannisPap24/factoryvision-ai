"""An isolated exercise inside Demo. No station root, case or model is accepted."""

from dataclasses import asdict
from uuid import uuid4

from PIL import ImageDraw

from factoryvision import virtual_lab as lab
from factoryvision.app import annotation_ui, language, presentation
from factoryvision.app.localized import st
from factoryvision.inference import surface_difference

OPEN = "fv_lab_open"
DRAFT = "fv_lab_trace"
VIEWS = ("Specimen", "Clean reference", "Difference map", "Measure a scratch")


def clear():
    for key in list(st.session_state):
        if key.startswith(("fv_lab_", "manual_entry_line_lab_")):
            st.session_state.pop(key)


def close_button():
    st.button("Close lab", on_click=clear, disabled=presentation.navigation_locked())


def _reset():
    clear()
    st.session_state[OPEN] = True


def _next():
    st.session_state["fv_lab_seed"] = st.session_state["fv_lab_seed"] % 9999 + 1


def _controls():
    if "fv_lab_recipe" not in st.session_state:
        # A browser can retain the old values after widget keys are deleted.
        # Explicitly send the defaults on both entry and reset.
        for field, value in asdict(lab.Recipe()).items():
            st.session_state["fv_lab_" + field] = value
        st.session_state["fv_lab_view"] = VIEWS[0]
        st.session_state["fv_lab_guide"] = False
    st.subheader("Virtual specimen", anchor="lab-settings")
    scene = st.selectbox("Mark pattern", lab.SCENES, key="fv_lab_scene")
    texture = st.selectbox("Metal finish", lab.TEXTURES, key="fv_lab_texture")
    a, b = st.columns(2, vertical_alignment="bottom")
    seed = a.number_input(
        "Specimen ID",
        1,
        9999,
        key="fv_lab_seed",
        help="Repeat the same ID and settings to reproduce both views.",
    )
    b.button("Next specimen", key="fv_lab_next", on_click=_next, width="stretch")
    scratch = scene in ("Single scratch", "Three scratches", "Mixed marks")
    with st.expander("Scratch geometry", expanded=True):
        length = st.slider("Target length (px)", 12, 144, key="fv_lab_length", disabled=not scratch)
        width = st.slider("Groove width (px)", 1, 9, key="fv_lab_width", disabled=not scratch)
        angle = st.slider("Clockwise angle (°)", 0, 179, key="fv_lab_angle", disabled=not scratch)
        if scene == "Three scratches":
            st.caption(
                "Length and angle set the first scratch. Each additional line is shorter and "
                "rotated."
            )
        elif not scratch:
            st.caption("Choose a scratch or mixed marks to edit this geometry.")
    with st.expander("Lighting and camera effects"):
        light = st.slider("Brightness change", -60, 60, key="fv_lab_light")
        glare = st.slider("Reflection strength", 0, 100, key="fv_lab_glare")
        blur = st.slider("Blur radius (px)", 0, 5, key="fv_lab_blur")
        noise = st.slider("Noise (SD)", 0, 24, key="fv_lab_noise")
        dx = st.slider("Horizontal shift (px)", -36, 36, step=3, key="fv_lab_dx")
        dy = st.slider("Vertical shift (px)", -36, 36, step=3, key="fv_lab_dy")
        st.caption("Positive shifts move the plate right or down. The light stays fixed.")
    st.button("Reset experiment", on_click=_reset, key="fv_lab_reset", width="stretch")
    st.caption("Changing settings clears your trace. Leaving the lab clears the exercise.")
    return lab.Recipe(scene, texture, seed, length, width, angle, light, glare, blur, noise, dx, dy)


def _readings(reading):
    cells = (
        ("Brightness", f"{reading.light:.2f}"),
        ("Edge contrast", f"{reading.edge:.2f}"),
        ("Near-white area", f"{reading.bright:.2f}%"),
    )
    items = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in cells)
    st.html(f'<dl class="fv-readings">{items}</dl>')


def _locations(pair):
    image = pair.specimen.copy()
    draw = ImageDraw.Draw(image)
    for index, mark in enumerate(pair.marks, 1):
        x, y = mark.center
        for radius, colour in ((83, "#101827"), (80, "#ffdb48")):
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=colour, width=3)
        draw.ellipse((x - 15, y - 95, x + 15, y - 65), fill="#101827", outline="#ffdb48", width=2)
        draw.text((x, y - 80), str(index), fill="white", anchor="mm", font_size=19)
    return image


def _difference(pair):
    comparison = pair.comparison
    if comparison.current.digest == comparison.reference.sample.digest:
        st.info("Identical grayscale frames. Add a mark or change the simulated capture.")
        return
    data = surface_difference.build(comparison)
    if data is None:
        st.warning("Alignment uncertain. Reduce reflections or blur before comparing.")
        return
    view = data.view()
    st.image(
        view.render(75),
        alt="Aligned synthetic differences over the current grayscale frame",
        output_format="PNG",
        width="stretch",
    )
    st.caption(
        language.message(
            "Comparison grid · 256 × 160 · Overlap {}% · Mean difference {}",
            language.label(f"{data.coverage:.2f}"),
            language.label(f"{view.mean:.3f}"),
        )
    )
    st.caption(
        "Brighter colours indicate larger grayscale changes. Stripes exclude unpaired "
        "edges. Lighting and noise also change the map."
    )


def _positions(pair, recipe):
    shift = pair.comparison.offset
    if shift is not None:
        st.caption(
            language.message(
                "Plate shift in pixels · Applied ({}, {}) · Estimated ({}, {})",
                recipe.dx,
                recipe.dy,
                int(shift[0]),
                int(shift[1]),
            )
        )
    elif pair.comparison.warnings:
        st.caption("Position uncertain. Check the framing and use distinct landmarks.")


def _key(pair):
    with st.expander("Generated positions and lengths"):
        if not pair.marks:
            st.caption("The control has no added marks.")
            return
        st.caption(
            "Original pixel centres before blur or noise. X increases right and Y down. "
            "Rounding endpoints can change the target length."
        )
        for n, m in enumerate(pair.marks, 1):
            st.markdown(
                language.message(
                    "**{} · {}** · Crop centre in full frame ({}, {})",
                    n,
                    language.label(m.kind),
                    *m.center,
                )
            )
            if m.ends:
                a, b = m.ends
                st.caption(
                    language.message(
                        "Endpoints ({}, {}) → ({}, {}) · {} px",
                        *a,
                        *b,
                        language.label(f"{m.length:.2f}"),
                    )
                )
                x, y, _, _ = m.crop
                st.caption(
                    language.message(
                        "For numeric entry in the crop · ({}, {}) → ({}, {})",
                        a[0] - x,
                        a[1] - y,
                        b[0] - x,
                        b[1] - y,
                    )
                )


def _measure(pair, token):
    scratches = [m for m in pair.marks if m.ends]
    if not scratches:
        st.info("Select a scratch pattern to practise tracing.")
        return
    index = 0
    if len(scratches) > 1:
        # A view change unmounts the selector. Keep its selection with the draft.
        if "fv_lab_pick" not in st.session_state:
            st.session_state["fv_lab_pick"] = st.session_state.get("fv_lab_selected", 0)
        index = st.selectbox(
            "Scratch to measure",
            range(len(scratches)),
            format_func=lambda n: str(n + 1),
            key="fv_lab_pick",
        )
        st.session_state["fv_lab_selected"] = index
    mark = scratches[index]
    with pair.specimen.crop(mark.crop) as crop:
        line = annotation_ui.edit(
            crop,
            None,
            f"lab_{token}_{index}_",
            st.session_state.get(DRAFT),
            draft_key=DRAFT,
            anchor="lab-trace",
        )
    if line is None:
        return
    length, delta, error = lab.check_trace(mark, line.points)
    st.markdown(
        language.message(
            "**Traced {} px** · Generated {} px · Length error {} px",
            language.label(f"{length:.2f}"),
            language.label(f"{mark.length:.2f}"),
            language.label(f"{delta:+.2f}"),
        )
    )
    st.caption(
        language.message(
            "Largest endpoint error {} px · Either tracing direction is accepted.",
            language.label(f"{error:.2f}"),
        )
    )
    st.caption(
        "Length error is traced minus generated. A matching length alone does not confirm "
        "the location."
    )


def render():
    controls, _, preview, _ = presentation.inspection_layout(False)
    with controls:
        recipe = _controls()
    if recipe != st.session_state.get("fv_lab_recipe"):
        st.session_state.pop("fv_lab_selected", None)
        if "fv_lab_pick" in st.session_state:
            st.session_state["fv_lab_pick"] = 0
        st.session_state["fv_lab_recipe"] = recipe
        st.session_state["fv_lab_token"] = uuid4().hex
        st.session_state.pop(DRAFT, None)
    pair = lab.generate(recipe)
    with preview, st.container(key="fv-lab-preview", gap="small"):
        view = st.radio(
            "Lab view", VIEWS, horizontal=True, key="fv_lab_view", label_visibility="collapsed"
        )
        if view == VIEWS[3]:
            _measure(pair, st.session_state["fv_lab_token"])
        elif view == VIEWS[2]:
            _difference(pair)
            _positions(pair, recipe)
        elif view == VIEWS[1]:
            st.image(
                pair.reference,
                alt="Synthetic reference plate without added marks",
                output_format="PNG",
                width="stretch",
            )
            _readings(pair.comparison.reference.sample.reading)
            st.caption("Clean reference · Same finish and ID, without simulated capture effects.")
        else:
            guide = st.checkbox("Show mark locations", key="fv_lab_guide", disabled=not pair.marks)
            st.image(
                _locations(pair) if guide else pair.specimen,
                alt="Generated metal plate with optional location guides",
                output_format="PNG",
                width="stretch",
            )
            _readings(pair.comparison.current.reading)
            _positions(pair, recipe)
        _key(pair)
        st.caption(
            "Synthetic frame · 768 × 480 px. Readings use the full frame without guides. No "
            "physical calibration, AI score or case is created."
        )
