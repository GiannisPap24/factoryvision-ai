"""Read-only, session-local aluminium checklist inside the existing 5K export boundary."""

import json
from collections import Counter
from html import escape

from factoryvision.app import aluminium_report as sheet
from factoryvision.app import language
from factoryvision.app.dataset_manager_ui import PREFIX
from factoryvision.app.localized import st
from factoryvision.domain import aluminium_evidence as evidence
from factoryvision.inference import inspection_access as access

_KEY = PREFIX + "aluminium_"


def _delivery(root, data):
    # Revalidate a signed-in supervisor on download and close the owner path on enrolment.
    deliver = access.download(data)
    if callable(deliver):
        return deliver
    return lambda: b"" if access.protected(root) else data


def _references(root):
    st.caption(
        "Use the aluminium template with numeric document codes only. Keep the codebook "
        "separate. Use a neutral filename. The report omits codes and filenames."
    )
    st.download_button(
        "Download blank template",
        _delivery(root, json.dumps(evidence.template(), indent=2).encode()),
        file_name="aluminium-template.json",
        mime="application/json",
        key=_KEY + "template",
        on_click="ignore",
    )
    upload = st.file_uploader(
        "Aluminium references · JSON up to 16 KiB",
        type="json",
        key=_KEY + "file",
        max_upload_size=1,
    )
    if upload is None:
        return None
    try:
        if upload.size > evidence.MAX_BYTES:
            raise ValueError
        return evidence.read_report(upload.getvalue())
    except ValueError:
        st.warning(
            "Cannot read these references. Use the unmodified aluminium template keys "
            "and enter only null or whole numbers from 1 to 999999999."
        )
        return None


def _summary(report):
    counts = report["declared_images"]
    total = sum(counts.values())
    images = f"{total:,}".replace(",", ".") if language.greek() else f"{total:,}"
    metrics = (
        ("Declared images", images),
        ("Scratch labels", counts["scratch"]),
        ("Distinct plates", language.label("Unknown")),
        ("Open checks", len(report["checks"])),
    )
    cells = "".join(
        f"<div><dt>{escape(language.label(label))}</dt><dd>{escape(str(value))}</dd></div>"
        for label, value in metrics
    )
    st.html(language.Literal(f'<dl class="fv-aluminium-summary">{cells}</dl>'))


def render(root):
    st.markdown("**Aluminium Evidence Register**")
    st.warning(language.message("Not cleared for evaluation · {}", language.label(sheet.NOTICE)))
    catalog = evidence.review(evidence.template())
    st.caption(
        language.message(
            "Chukyo University · {} · Text review {} · Release unverified",
            catalog["collection"],
            catalog["dossier_date"],
        )
    )
    _summary(catalog)
    st.caption(
        "Count each plate once when referring a suspected scratch for human reinspection. "
        "Image counts do not establish independence."
    )
    use_refs = st.toggle("Use document references", key=_KEY + "use")
    report = _references(root) if use_refs else catalog
    counts = Counter(check["owner"] for check in catalog["checks"].values())
    # Streamlit may serialize a mounted widget after a locale switch.
    options = {sheet.ALL: language.label(sheet.ALL)}
    for key, label in sheet.ROLES.items():
        options[key] = f"{language.label(label)} ({counts[key]})"

    left, right = st.columns([3, 2], vertical_alignment="bottom")
    with left:
        owner = st.selectbox(
            "Responsible role", options.keys(), format_func=options.__getitem__, key=_KEY + "role"
        )
    # Keep the filter mounted during replacement. Never export the preceding file.
    if report is None:
        return
    greek = language.greek()
    selected = sheet.rows(report, owner, greek=greek)
    locale = "el" if greek else "en"
    scope = "all" if owner == sheet.ALL else owner
    with right:
        st.download_button(
            "Download report (PDF)",
            _delivery(root, sheet.render(report, owner, greek=greek)),
            file_name=f"FactoryVision-aluminium-{scope}-{locale}.pdf",
            mime="application/pdf",
            icon=":material/download:",
            width="stretch",
            on_click="ignore",
            key=_KEY + f"pdf_{scope}_{locale}",
        )
    st.markdown(
        language.message("Showing {} of {} open checks", len(selected), sum(counts.values()))
    )
    st.caption("The PDF includes the visible checks in the current language.")
    if use_refs:
        st.caption(sheet.POINTERS)
    for row in selected:
        heading = f"{row.number:02d} · {row.title} · {row.owner}"
        if row.supplied:
            heading += " · " + language.label("Reference supplied")
        with st.expander(language.Literal(heading), expanded=len(selected) == 1):
            st.markdown(language.message("**Needed** · {}", row.needed))
            st.write(language.message("Known · {}", row.known))
            st.caption(language.message("Source · `{}`", row.source))
            if use_refs and not row.supplied:
                st.caption("No reference supplied")
    st.caption(sheet.SCOPE)
