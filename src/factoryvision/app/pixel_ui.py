"""Source-pixel inspection before resizing. No data leaves this viewer."""

from PIL import Image, ImageDraw

from factoryvision.app.localized import st

_OPEN = "fv_pixel_open"


def clear():
    for key in list(st.session_state):
        if key.startswith("fv_pixel_"):
            st.session_state.pop(key, None)


def _toggle():
    st.session_state[_OPEN] = not st.session_state.get(_OPEN, False)


def _step(key, delta, last):
    if key in st.session_state:
        st.session_state[key] = max(0, min(last, st.session_state[key] + delta))


def _axis(column, label, extent, side):
    last = max(0, extent - side)
    key = f"fv_pixel_{label[0]}_{side}_{last}"
    if key not in st.session_state:
        st.session_state[key] = last // 2
    value = column.slider(label, 0, max(1, last), disabled=not last, key=key)
    return value, key, last


def _steps(horizontal, vertical):
    # The same bounded coordinates as the sliders, without precise dragging.
    with st.container(key="fv-pixel-steps", horizontal=True, gap="xsmall"):
        for (value, key, last), delta, direction, label, help_text in (
            (horizontal, -1, "back", "Left", "Move left one pixel"),
            (horizontal, 1, "forward", "Right", "Move right one pixel"),
            (vertical, -1, "upward", "Up", "Move up one pixel"),
            (vertical, 1, "downward", "Down", "Move down one pixel"),
        ):
            st.button(
                label,
                icon=f":material/arrow_{direction}:",
                key=f"{key}_{direction}",
                help=help_text,
                disabled=not 0 <= value + delta <= last,
                on_click=_step,
                args=(key, delta, last),
                width="stretch",
            )


def _context(image, box):
    scale = min(1, 320 / max(image.size))
    size = tuple(max(1, round(n * scale)) for n in image.size)
    view = image.resize(size, Image.Resampling.BILINEAR)
    x, y, r, b = box
    bounds = (
        round(x * view.width / image.width),
        round(y * view.height / image.height),
        round((r - 1) * view.width / image.width),
        round((b - 1) * view.height / image.height),
    )
    draw = ImageDraw.Draw(view)
    draw.rectangle(bounds, outline="black", width=4)
    draw.rectangle(bounds, outline="#ffdc58", width=2)
    return view


def inspect(image):
    active = st.session_state.get(_OPEN, False)
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown("**Input preview**", width="stretch")
        st.button(
            "Back to preview" if active else "Pixel detail",
            key="fv_pixel_button",
            on_click=_toggle,
            icon=":material/zoom_out:" if active else ":material/zoom_in:",
            shortcut="Alt+I",
            help="Toggle original pixel detail. Does not run an inspection.",
        )
    if not active:
        return
    with st.container(key="fv-pixel-detail", gap="small"):
        side = st.select_slider(
            "Detail size (px)", (64, 128, 256, 512, 1024), value=256, key="fv_pixel_size"
        )
        first, second = st.columns(2)
        horizontal = _axis(first, "X origin (px)", image.width, side)
        vertical = _axis(second, "Y origin (px)", image.height, side)
        _steps(horizontal, vertical)
        x, y = horizontal[0], vertical[0]
        box = x, y, min(x + side, image.width), min(y + side, image.height)
        with image.crop(box) as crop:
            st.image(
                crop,
                width="stretch",
                output_format="PNG",
                caption=f"{crop.width} × {crop.height} px"
                f" · X {x}–{box[2] - 1} · Y {y}–{box[3] - 1}",
                alt="Selected region from the original RGB input",
            )
        with _context(image, box) as view:
            st.image(
                view,
                width="stretch",
                caption=f"Source · {image.width} × {image.height} px",
                alt="Yellow rectangle on the complete input",
            )
        st.caption(
            "The crop is scaled to this screen. Use the buttons or the slider arrow keys "
            "to move by one pixel. Readings and inspection still use the full input."
        )
