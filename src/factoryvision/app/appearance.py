"""Per-session display preference. Never mutate the shared Streamlit config."""

import streamlit as st

from factoryvision.app import language

KEY = "fv_appearance"
_PICKER = "fv_change_appearance"


def dark():
    return st.session_state.get(KEY) == "dark"


def _switch():
    st.session_state[KEY] = st.session_state[_PICKER]


def selector():
    selected = "dark" if dark() else "light"
    if st.session_state.get(language.CHANGED):
        # Re-send the current choice when the option labels change language.
        st.session_state[_PICKER] = selected
    labels = {
        "light": ":material/light_mode: " + language.label("Light"),
        "dark": ":material/dark_mode: " + language.label("Dark"),
    }
    st.segmented_control(
        language.label("Color theme"),
        tuple(labels),
        default=None if st.session_state.get(language.CHANGED) else selected,
        format_func=labels.get,
        required=True,
        on_change=_switch,
        key=_PICKER,
        label_visibility="collapsed",
    )
