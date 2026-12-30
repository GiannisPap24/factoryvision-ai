"""Presentation adapter for the Streamlit calls used by this workbench.

Use the public API without changing Streamlit or sharing a locale between sessions.
Widget keys and option values stay in the original language in both modes.
"""

from functools import partial

import streamlit

from factoryvision.app import language

_LABELS = {
    "title",
    "subheader",
    "markdown",
    "write",
    "text",
    "caption",
    "warning",
    "error",
    "success",
    "info",
    "spinner",
    "expander",
    "button",
    "download_button",
    "link_button",
    "form_submit_button",
    "metric",
}
_OPTIONS = {"selectbox", "radio", "multiselect", "select_slider"}
_FIELDS = _OPTIONS | {
    "checkbox",
    "toggle",
    "text_input",
    "text_area",
    "file_uploader",
    "camera_input",
    "slider",
    "date_input",
    "number_input",
}
_RAW_OPTIONS = {
    "Manage account",
    "Account to update",
    "Product / lot / serial",
    "First production lot",
    "Second production lot",
}
_SPECIAL = {"html", "image", "progress", "tabs", "table", "columns", "empty", "container"}


def _option(formatter, option):
    return language.translate(formatter(option))


def _render(name, method, *args, **kwargs):
    if name == "columns":
        return [View(column) for column in method(*args, **kwargs)]
    if name in {"empty", "container"}:
        return View(method(*args, **kwargs))
    if name in _FIELDS and not kwargs.get("key"):
        # An implicit Streamlit ID contains the label. Give the few unkeyed
        # filters and scenario inputs their English identity in both languages.
        kwargs["key"] = "fv_field_" + args[0]
    if name in _OPTIONS and streamlit.session_state.get(language.CHANGED):
        # Streamlit's browser keeps the old formatted string for a keyed
        # selection unless the server explicitly sends its current value.
        # Re-emit only mounted options. Do not trigger their change handlers.
        key = kwargs["key"]
        if key in streamlit.session_state:
            current = streamlit.session_state[key]
            streamlit.session_state[key] = current
            # Streamlit forbids simultaneous default and session overrides.
            if name == "multiselect":
                kwargs.pop("default", None)
            elif name == "select_slider":
                kwargs.pop("value", None)
            elif kwargs.get("index") is not None:
                kwargs.pop("index", None)
    if language.greek():
        tr = language.translate
        if name in {"selectbox", "multiselect"} and "placeholder" not in kwargs:
            options = args[1] if len(args) > 1 else kwargs.get("options")
            if hasattr(options, "__len__") and len(options) == 0:
                kwargs["placeholder"] = "Δεν υπάρχουν διαθέσιμες επιλογές"
                kwargs["disabled"] = True
            else:
                kwargs["placeholder"] = "Επίλεξε τιμή"
        for key in ("help", "placeholder", "caption", "alt", "text"):
            if key in kwargs:
                kwargs[key] = tr(kwargs[key])
        if name in _OPTIONS and args[0] not in _RAW_OPTIONS:
            kwargs["format_func"] = partial(_option, kwargs.get("format_func", str))
        if name == "html":
            args = (language.markup(args[0]), *args[1:])
        elif name == "table":
            args = (language.table(args[0]), *args[1:])
        elif name == "tabs":
            args = ([tr(label) for label in args[0]], *args[1:])
        elif name in _LABELS or name in _FIELDS:
            args = (tr(args[0]), *args[1:])
            if name == "metric":
                args = (args[0], tr(args[1]), *args[2:])
    result = method(*args, **kwargs)
    return View(result) if name == "progress" else result


class View:
    """Apply the same rules to column and placeholder calls as to top-level calls."""

    def __init__(self, target):
        self.target = target

    def __getattr__(self, name):
        method = getattr(self.target, name)
        if name in _LABELS or name in _FIELDS or name in _SPECIAL:
            return partial(_render, name, method)
        return method

    def __enter__(self):
        self.target.__enter__()
        return self

    def __exit__(self, *exc):
        return self.target.__exit__(*exc)


st = View(streamlit)
