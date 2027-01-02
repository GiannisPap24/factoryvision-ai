"""Public documentation only. Keep source review isolated from study data."""

import json
from html import escape

from factoryvision.app import aluminium_report, language
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app.localized import st
from factoryvision.domain import dataset_sources

_KEY = panel.PREFIX + "sources_"
PRIMARY = _KEY + "first"
_SECOND = _KEY + "second"
_NONE = "No comparison"


def _reset_comparison():
    if st.session_state.get(_SECOND) == st.session_state[PRIMARY]:
        st.session_state[_SECOND] = _NONE


def _count(value):
    if value is None:
        return language.label("Unknown")
    return f"{value:,}".replace(",", ".") if language.greek() else f"{value:,}"


def _summary(key, row):
    with st.container(border=True, gap="small"):
        st.caption(language.Literal(f"{row['provider']}  /  {row['identifier']}"))
        st.markdown(language.Literal(f"**{row['title']}**"))
        st.markdown(language.message("**Open issue** · {}", language.label(row["issue"])))
        dims = row["reported_dimensions"]
        readings = (
            ("Declared images", _count(row["reported_images"])),
            ("Reported plates", _count(row["reported_plates"])),
            ("Frame size", " × ".join(map(str, dims)) if dims else language.label("Unknown")),
        )
        cells = "".join(
            f"<div><dt>{escape(language.label(label))}</dt><dd>{escape(value)}</dd></div>"
            for label, value in readings
        )
        st.html(language.Literal(f'<dl class="fv-source-readings">{cells}</dl>'))
        licence = row["declared_license"] or language.label("Unverified")
        st.markdown(language.message("**Listed licence** · {}", licence))
        st.write(row["access"])
        st.markdown("**Capture and grouping**")
        st.write(row["acquisition"])
        if key == "fraunhofer":
            st.caption(
                "The reported frame exceeds the 2.5 MP proposal limit. "
                "No resizing or import has been performed."
            )
        st.markdown("**Label evidence**")
        st.write(row["labels"])
        st.info(row["next_step"])
        with st.expander(language.message("Sources · {}", row["provider"])):
            for code, ref in row["references"].items():
                st.text(language.Literal(f"{code}  {ref}"))


def _fraunhofer(checks):
    st.markdown("**Fraunhofer · evidence gaps**")
    st.caption(
        "The paper assigns 10 plates to training, one to threshold selection and seven "
        "to testing. These assignments grant no independent status in FactoryVision."
    )
    choices = {
        key: f"{i:02d} · {language.label(aluminium_report.TITLES[key])}"
        for i, key in enumerate(checks, 1)
    }
    selected = st.selectbox(
        "Open check", choices.keys(), format_func=choices.__getitem__, key=_KEY + "check"
    )
    check = checks[selected]
    st.caption(
        language.message(
            "{} unverified checks · {} · {}",
            len(checks),
            language.label(aluminium_report.ROLES[check["owner"]]),
            " / ".join(check["references"]),
        )
    )
    st.write(language.message("Known · {}", language.label(check["known"])))
    st.markdown(language.message("**Needed** · {}", language.label(check["needed"])))


def render(root):
    st.markdown("**Dataset Source Registry**")
    st.warning("Public descriptions only. No source is cleared for access, mixing or evaluation.")
    data = dataset_sources.report()
    sources = data["sources"]
    names = {key: row["provider"] for key, row in sources.items()}
    st.caption(
        language.message(
            "{} sources · Reviewed {} · Compare one pair at a time.",
            len(sources),
            data["review_date"],
        )
    )
    first, second = st.columns(2)
    primary = first.selectbox(
        "Primary source",
        names.keys(),
        format_func=names.__getitem__,
        on_change=_reset_comparison,
        key=PRIMARY,
    )
    others = {_NONE: _NONE, **{key: name for key, name in names.items() if key != primary}}
    compare = second.selectbox(
        "Compare with",
        others.keys(),
        format_func=others.__getitem__,
        key=_SECOND,
    )
    selection = [primary] if compare == _NONE else [primary, compare]
    if len(selection) == 1:
        _summary(primary, sources[primary])
    else:
        for column, key in zip(st.columns(2), selection, strict=True):
            with column:
                _summary(key, sources[key])
    if "fraunhofer" in selection:
        _fraunhofer(sources["fraunhofer"]["checks"])
    st.caption(
        "Prior exposure, group independence and overlap remain unverified. "
        "The JSON contains public metadata in English for the selected sources only."
    )
    st.download_button(
        "Download source review (JSON)",
        panel.evidence_download(
            root, json.dumps(dataset_sources.report(selection), indent=2).encode()
        ),
        file_name="FactoryVision-sources-" + "-".join(selection) + ".json",
        key=_KEY + "download_" + "_".join(selection),
        on_click="ignore",
        mime="application/json",
    )
    return primary
