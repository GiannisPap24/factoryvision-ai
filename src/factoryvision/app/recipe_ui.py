"""A copyable setup for comparing repeated shots across sessions."""

from factoryvision.app.localized import st
from factoryvision.inference import recipe
from factoryvision.inference.reporting import ReportInvalid


def clear():
    st.session_state.pop("recipe_check", None)
    st.session_state.pop("pinned_setup", None)


def _pin(code):
    if code is None:
        st.session_state.pop("pinned_setup", None)
    else:
        st.session_state["pinned_setup"] = code


def _comparison(setup, code, *, pinned):
    try:
        level, contrast = recipe.compare(setup, code)
    except ValueError as exc:
        st.warning(("Pinned setup · " if pinned else "Pasted code · ") + str(exc))
        return
    edge = "Unavailable" if contrast is None else f"{contrast:+.2f}"
    if pinned:
        st.markdown("**Pinned setup · Fields match**")
        st.caption(f"Current minus pinned · Brightness {level:+.2f} · Edge contrast {edge}")
    else:
        st.markdown("**Setup fields match**")
        st.caption(f"Current minus saved · Brightness {level:+.2f} · Edge contrast {edge}")


def render(values, category, model_id):
    pinned = st.session_state.get("pinned_setup")
    if values is None:
        if pinned:
            st.caption("Setup pinned · Waiting for a valid frame to compare.")
            st.button("Unpin setup", on_click=_pin, args=(None,))
        return
    try:
        setup = recipe.current_setup(values, category, st.session_state["inspect_source"], model_id)
    except ReportInvalid:
        st.caption("Recipe unavailable. Model metadata could not be verified.")
        if pinned:
            st.button("Unpin setup", on_click=_pin, args=(None,))
        return
    code = recipe.encode(setup)
    if pinned:
        with st.container(border=True, gap="xsmall"):
            _comparison(setup, pinned, pinned=True)
            st.caption("Check camera position, exposure and lighting separately.")
            st.button("Unpin setup", on_click=_pin, args=(None,))
    with st.expander("Inspection recipe"):
        mode = model_id or "Preview only · No available model selected"
        st.caption(f"{mode} · {setup['source']} · {setup['width']} × {setup['height']} px")
        if not pinned:
            st.button("Pin current setup", on_click=_pin, args=(code,), icon=":material/push_pin:")
            st.caption(
                "Compare each new preview in Inspect. Only the setup code stays in this "
                "session. Clearing, stopping the camera or switching source, category or "
                "workspace removes the pin."
            )
        st.caption(
            "Copy this code to check another shot. It contains setup details and readings "
            "only. No settings are applied."
        )
        st.code(code, language="json", wrap_lines=True)
        text = st.text_input(
            "Paste a previous setup code", max_chars=recipe.MAX_LENGTH, key="recipe_check"
        )
        if text:
            _comparison(setup, text, pinned=False)
