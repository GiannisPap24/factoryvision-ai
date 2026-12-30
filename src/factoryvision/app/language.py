"""Session-local display strings. Never translate a stored value or a protocol payload."""

import json
import re
from html import escape, unescape
from importlib.resources import files

import streamlit as st

KEY = "fv_language"
CHANGED = "fv_language_changed"
GREEK = json.loads(files("factoryvision.app").joinpath("el.json").read_text(encoding="utf-8"))
# Match only approved UI messages. Use literal separators, not a regex built from user data.
_TEMPLATES = sorted(
    ((source.split("{}"), target) for source, target in GREEK.items() if "{}" in source),
    key=lambda pair: sum(map(len, pair[0])),
    reverse=True,
)
_NUMBER = re.compile(
    r"([+−-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+))(%| ms| s| px| GiB| MiB| €)?"
)
_MARKUP = re.compile(r'(?<=>)[^<>]+(?=<)|(?<=aria-label=")[^"]+|(?<=alt=")[^"]+')
_LINK = re.compile(r"\[([^\]]+)\](\(#[a-z-]+\))")


def greek():
    return st.session_state.get(KEY) == "el"


def _switch():
    st.session_state[KEY] = st.session_state["fv_change_language"]
    st.session_state[CHANGED] = True


def selector():
    st.segmented_control(
        "Language / Γλώσσα",
        ("en", "el"),
        default="el" if greek() else "en",
        format_func={"en": "EN", "el": "ΕΛ"}.get,
        required=True,
        on_change=_switch,
        key="fv_change_language",
        label_visibility="collapsed",
        help="English / Ελληνικά",
    )


def _field(value):
    """Format simple measurements and known labels. Codes and timestamps stay literal."""
    if value in GREEK:
        return GREEK[value]
    if _NUMBER.fullmatch(value):
        return value.translate(str.maketrans(".,", ",."))
    return value


def _match(value, parts):
    if not value.startswith(parts[0]) or not value.endswith(parts[-1]):
        return None
    content = value[len(parts[0]) : len(value) - len(parts[-1])]
    values = []
    for sep in parts[1:-1]:
        first, found, content = content.partition(sep)
        if not found:
            return None
        values.append(first)
    return [*values, content]


class Literal(str):
    """Already rendered. Opaque identifiers must never be treated as labels."""


def label(value):
    return translate(value) if greek() else value


def message(template, *values):
    """Translate a known sentence first, then insert opaque station data."""
    return Literal((GREEK.get(template, template) if greek() else template).format(*values))


def translate(value):
    """Translate a display label. No language or per-session data is cached here."""
    if not isinstance(value, str) or isinstance(value, Literal) or not value.strip():
        return value
    if value != value.strip():
        return value.replace(value.strip(), translate(value.strip()))
    if value in GREEK:
        return GREEK[value]
    if link := _LINK.fullmatch(value):
        return "[" + translate(link[1]) + "]" + link[2]
    if "\n" in value:
        return "\n".join(map(translate, value.split("\n")))
    if value.startswith("|") and value.endswith("|"):
        return "|".join(map(translate, value.split("|")))
    if value.startswith("€") and _NUMBER.fullmatch(value[1:]):
        return _field(value[1:]) + " €"
    for parts, target in _TEMPLATES:
        if (fields := _match(value, parts)) is not None:
            if any(" · " in field for field in fields):
                continue
            return target.format(*map(_field, fields))
    if value.startswith("**") and value.endswith("**") and len(value) > 4:
        return "**" + translate(value[2:-2]) + "**"
    for sep in ("  ·  ", " · ", "   /   "):
        if sep in value:
            return sep.join(map(translate, value.split(sep)))
    prefix, sep, body = value.partition(": ")
    if sep and (prefix in GREEK or prefix + ":" in GREEK or prefix.startswith("Demo ")):
        return (
            translate(prefix + ":" if prefix + ":" in GREEK else prefix) + " · " + translate(body)
        )
    if ". " in value:
        first, _, rest = value.partition(". ")
        if first in GREEK or first + "." in GREEK:
            return GREEK.get(first + ".", translate(first) + ".") + " " + translate(rest)
    if re.fullmatch(r"\d+ of \d+", value):
        return value.replace(" of ", " από ")
    return _field(value)


def markup(source):
    """Only local static fragments. Leave tags, URLs, CSS and scripts untouched."""
    if (
        isinstance(source, Literal)
        or not source.startswith("<")
        or source.startswith(("<style", "<script", "<header"))
    ):
        return source

    def replace(match):
        original = unescape(match[0])
        result = translate(original)
        return match[0] if original == result else escape(result)

    return _MARKUP.sub(replace, source)


# Free text and identifiers must remain verbatim even if identical to a UI term.
_RAW_COLUMNS = frozenset(
    {
        "Account",
        "Operator",
        "Reviewer",
        "Actor",
        "Saved by",
        "Comment",
        "Note",
        "Notes",
        "Review note",
        "Product",
        "Product code",
        "Serial",
        "Line",
        "Shift",
        "Station",
        "Lot",
        "Lot / serial",
        "Part",
        "Reference",
        "Setup",
        "Production lot",
        "View",
        "Batch",
        "ID",
        "Case ID",
        "Run ID",
        "SHA-256",
        "Reference ID",
    }
)


def table(data):
    if isinstance(data, tuple):
        return tuple(table(row) for row in data)
    if isinstance(data, list):
        return [table(row) for row in data]
    if isinstance(data, dict):
        return {translate(k): v if k in _RAW_COLUMNS else table(v) for k, v in data.items()}
    return translate(data)
