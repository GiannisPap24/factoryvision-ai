"""Numbered human findings on one frame. Reports reconstruct approved crops only."""

from dataclasses import dataclass, field, replace
from hashlib import sha256
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont

from factoryvision.app import annotation_ui, language, measurement_ui
from factoryvision.app.localized import st
from factoryvision.inference import (
    metal_surface,
    root_cause,
    surface_annotation,
    surface_measurement,
)
from factoryvision.inference import surface_map as maps

STATE = "manual_entry_map"
DRAFT = "manual_entry_map_line"
_INK = "#0C1C29"
_ACCENT = "#FFDC67"
_OTHER = "#63F1EF"


@dataclass(frozen=True)
class Draft:
    binding: str
    scale: surface_measurement.Scale | None
    extras: tuple[maps.Finding, ...] = ()
    editing: int | None = None
    epoch: str = field(default_factory=lambda: uuid4().hex)


def _badge(origin, used, occupied):
    x, y = origin
    fallback = None
    for radius in (40, 84, 128, 172):
        for dx, dy in ((1, -1), (-1, -1), (1, 1), (-1, 1), (0, -1), (0, 1), (1, 0), (-1, 0)):
            p, q = x + radius * dx, y + radius * dy
            if (
                24 <= p <= 936
                and 24 <= q <= 576
                and all((p - u) ** 2 + (q - v) ** 2 >= 46**2 for u, v in used)
            ):
                if not occupied.getpixel((p, q)):
                    return p, q
                fallback = fallback or (p, q)
    return fallback or (max(24, min(x, 936)), max(24, min(y, 576)))


def _labels(paths):
    # Compute once in finding order so that changing focus never moves the numbers.
    occupied = Image.new("1", (960, 600))
    mask = ImageDraw.Draw(occupied)
    for path in paths:
        mask.line(path, fill=1, width=56)
        for x, y in path:
            mask.ellipse((x - 28, y - 28, x + 28, y + 28), fill=1)
    labels = []
    for path in paths:
        labels.append(_badge(path[0], labels, occupied))
    return labels


def render(setup, entries, images, selected, frame=None):
    """Project crop centres into a fixed viewport, with no writes to the input images."""
    dims = setup.width, setup.height
    scale = min(900 / dims[0], 540 / dims[1])
    width, height = (max(1, round(n * scale)) for n in dims)
    x0, y0 = (960 - width) // 2, (600 - height) // 2

    def xy(x, y):
        return x0 + round(width * x / dims[0]), y0 + round(height * y / dims[1])

    def rect(box):
        return (*xy(*box[:2]), *xy(*box[2:]))

    canvas = Image.new("RGB", (960, 600), _INK)
    order = [i for i in range(len(entries)) if i != selected] + [selected]
    if frame is not None:
        canvas.paste(frame.resize((width, height), Image.Resampling.BILINEAR), (x0, y0))
    else:
        for i in order:
            box = entries[i].box
            x, y, r, b = rect(maps.bounds(dims, box))
            tile = images[box].resize((max(1, r - x), max(1, b - y)), Image.Resampling.BILINEAR)
            canvas.paste(tile, (x, y))
    pen = ImageDraw.Draw(canvas)
    pen.rectangle(rect(setup.bounds()), outline="#B2C7D9", width=2)
    font = ImageFont.load_default(size=25)
    paths = []
    for entry in entries:
        bounds = maps.bounds(dims, entry.box)
        paths.append(
            [xy(*maps.project(p, bounds, images[entry.box].size)) for p in entry.line.points]
        )
    labels = _labels(paths)
    pen.rectangle(rect(maps.bounds(dims, entries[selected].box)), outline=_ACCENT, width=3)
    for i in order:
        color = _ACCENT if selected == i else _OTHER
        pen.line((paths[i][0], labels[i]), fill=_INK, width=5)
        pen.line((paths[i][0], labels[i]), fill=color, width=2)
    for i in order:
        points = paths[i]
        color = _ACCENT if selected == i else _OTHER
        pen.line(points, fill=_INK, width=10, joint="curve")
        pen.line(points, fill=color, width=6, joint="curve")
    for i, (x, y) in enumerate(labels):
        color = _ACCENT if selected == i else _OTHER
        pen.ellipse((x - 21, y - 21, x + 21, y + 21), fill=color, outline=_INK, width=3)
        pen.text((x, y), str(i + 1), fill=_INK, font=font, anchor="mm")
    return canvas


def _overview(setup_case, entries, images, key, frame=None):
    titles = tuple(
        language.Literal(f"{i} · {language.label(f.defect)}") for i, f in enumerate(entries, 1)
    )

    def title(i):
        return titles[i]

    focus = st.selectbox("Focus finding", list(range(len(entries))), format_func=title, key=key)
    st.image(
        render(setup_case.setup, entries, images, focus, frame),
        alt="Numbered findings with the selected region outlined. Details follow.",
        output_format="PNG",
        width="stretch",
    )
    st.caption(
        "Saved regions only. Blank areas have no retained image. "
        "The outline shows the selected crop."
        if frame is None
        else "The full photo is for preview only. The outline shows the selected crop."
    )
    dims = setup_case.setup.width, setup_case.setup.height
    for i, entry in enumerate(entries):
        line = entry.line
        measured = surface_measurement.measure(
            line, images[entry.box].size, maps.bounds(dims, entry.box), setup_case
        )
        length = language.label(f"{measured.pixels.length:.2f}") + " px"
        if measured.millimetres:
            length += " · " + measurement_ui._distance(measured.millimetres.length) + " mm"
        grade = language.label(line.grade.level if line.grade else "Undetermined")
        st.write(
            language.message(
                "{} · {} · Provisional severity {} · X {}% · Y {}%",
                title(i),
                length,
                grade,
                *(language.label(f"{p:.1f}") for p in measured.position),
            )
        )
        if line.verdict:
            st.caption(language.message("Finding {} · {}", i + 1, language.label(line.verdict)))
    st.caption(
        "X and Y locate the halfway point in the inspection area. Review each trace on its crop."
    )
    st.caption("Case review, causes and reinspection refer to finding 1. No automatic decision.")
    x, y, r, b = entries[focus].box
    image = images[entries[focus].box]
    st.caption(
        language.message(
            "Finding {} · Crop {} × {} px · Horizontal {}–{}% · Vertical {}–{}%",
            focus + 1,
            *image.size,
            x,
            r,
            y,
            b,
        )
    )
    st.image(
        image,
        caption="Selected crop without marks",
        alt="Selected crop without marks",
        output_format="PNG",
        width=image.width,
    )
    return focus


def saved(case, images):
    st.subheader("Surface map", anchor="surface-map")
    focus = _overview(case.surface, case.findings, images, "saved_map_" + case.version)
    image = images[case.findings[focus].box]
    annotation_ui.saved(case, image, selected=focus)
    measurement_ui.saved(case, selected=focus, size=image.size)


def locations(case):
    return tuple(
        st.selectbox(
            language.message("Location of finding {} · {}", n, language.label(f.defect)),
            surface_annotation.VERDICTS,
            index=None,
            placeholder="Compare the line with the saved crop",
            key=f"line_location_{case.version}_{n}",
        )
        for n, f in enumerate(case.findings, 1)
    )


def _advance(draft, extras, editing=None, box=None):
    st.session_state[STATE] = Draft(draft.binding, draft.scale, extras, editing)
    st.session_state.pop(DRAFT, None)
    if box:
        st.session_state["manual_entry_extra_initial"] = box
        st.session_state["manual_entry_extra_sliders"] = uuid4().hex
    st.rerun()


def _valid(surface, primary, size, extras):
    try:
        maps.validate(surface, primary, size, extras, root_cause.DEFECTS, reviewed=False)
    except ValueError as exc:
        st.warning(str(exc) if str(exc) in (maps.COVERAGE, maps.DUPLICATE) else maps.INVALID)
        return False
    return True


def _editor(draft, primary, image, crop, surface, prior, draw):
    index = draft.editing
    extras = draft.extras
    current = extras[index] if index < len(extras) else primary
    key = "manual_entry_extra_" + draft.epoch
    st.markdown(language.message("**Finding {}**", index + 2))
    if st.button("Cancel edit", key=key + "cancel"):
        _advance(draft, extras)
    defects = root_cause.DEFECTS
    if surface.outcome == metal_surface.NEGATIVE:
        defects = tuple(d for d in defects if d != "Scratch")
    elif surface.outcome == metal_surface.UNABLE:
        defects = ("Scratch",)
    defect = st.selectbox(
        "Additional finding type", defects, index=defects.index(current.defect), key=key + "type"
    )
    box = primary.box
    region = crop
    if st.toggle("Use another region", value=current.box != primary.box, key=key + "other"):
        st.caption(
            "Choose a region inside the inspection area. "
            "New crops are limited to 128 × 128 px. "
            "Keep total coverage at or below 75%, counting overlaps."
        )
        box = draw(image, draft.epoch, surface.setup, extra=True)
        x, y, r, b = surface.setup.roi
        if not (x <= box[0] < box[2] <= r and y <= box[1] < box[3] <= b):
            st.warning("Keep the entire crop inside the inspection area.")
            return
        if box != primary.box:
            try:
                region = maps.crop(image, box)
            except ValueError:
                st.warning(maps.INVALID)
                return
            if min(region.size) < 2 or max(region.size) > 8 * min(region.size):
                st.warning("Widen the narrow side of the crop to draw a line.")
                return
    st.image(
        region,
        caption="Selected crop without marks",
        alt="Unmarked region for the next finding",
        output_format="PNG",
        width=region.width,
    )
    token = sha256(repr((key, box, defect)).encode()).hexdigest()
    line = annotation_ui.edit(region, defect, token, prior, draft_key=DRAFT, anchor="map-line")
    if line is None:
        return
    line = measurement_ui.edit(
        replace(line, scale=draft.scale),
        region.size,
        box,
        surface,
        token,
        st.session_state[DRAFT][1],
        mapped=True,
    )
    if line is None:
        return
    proposed = (*extras[:index], maps.Finding(defect, box, line), *extras[index + 1 :])
    if _valid(surface, primary, crop.size, proposed) and st.button(
        "Add to map" if index == len(extras) else "Replace finding",
        type="primary",
        key=key + "apply",
    ):
        _advance(draft, proposed)


def edit(image, crop, box, observation, surface, annotation, binding, prior, prior_extra, draw):
    draft = (
        prior
        if prior and prior.binding == binding and prior.scale == annotation.scale
        else Draft(binding, annotation.scale)
    )
    st.session_state[STATE] = draft
    primary = maps.Finding(observation.defect, box, annotation)
    extras = draft.extras
    key = "manual_entry_map_" + draft.epoch
    st.subheader("Surface map", anchor="surface-map")
    st.caption(
        "Up to five findings on this part. Complete finding 1 first. "
        "Changing its crop, type, setup or scale, or clearing its line resets the map."
    )
    if draft.editing is not None:
        _editor(draft, primary, image, crop, surface, prior_extra, draw)
        return None
    st.session_state.pop(DRAFT, None)
    valid = True
    if extras:
        images = {box: crop, **{b: maps.crop(image, b) for b in maps.regions(box, extras)}}
        focus = _overview(surface, (primary, *extras), images, key + "focus", image)
        if focus:
            with st.container(horizontal=True):
                if st.button(language.message("Redraw finding {}", focus + 1), key=key + "redraw"):
                    _advance(draft, extras, focus - 1, extras[focus - 1].box)
                if st.button(language.message("Remove finding {}", focus + 1), key=key + "remove"):
                    _advance(draft, extras[: focus - 1] + extras[focus:])
        else:
            st.caption("Edit finding 1 above. Select another finding to redraw or remove it.")
        valid = _valid(surface, primary, crop.size, extras)
    if len(extras) + 1 < maps.MAX_FINDINGS and st.button("Add another finding", key=key + "add"):
        _advance(draft, extras, len(extras), box)
    return extras if valid else None
