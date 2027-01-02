"""Visible plate counts and a development-only sampling comparison."""

import json
from html import escape

from factoryvision.app import dataset_labels_ui, language
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app.localized import st
from factoryvision.domain import balancing as balance
from factoryvision.inference import dataset_balancing as service

PREFIX = panel.PREFIX + "balance_"
AXES = {
    "Defect type": "defect",
    "Source": "source",
    "Surface finish": "finish",
    "Defect origin": "origin",
}
METHODS = {"Moderate adjustment": balance.MODERATE, "Equal category shares": balance.EQUAL}
VALUES = {
    **dataset_labels_ui.TERMS,
    "matte": "Matte",
    "brushed": "Brushed",
    "polished": "Polished",
    "production": "Production mark",
    "induced": "Induced mark",
    "rendered": "Rendered mark",
}
ISSUES = {
    "unassigned": "No development designation",
    "label_review": "Review the original label",
    "mixed_defects": "Different findings on one plate",
    "missing_finish": "Finish missing",
    "missing_origin": "Origin missing",
    "missing_source": "Source missing",
    "linked_plates": "Shared capture across plates",
    "conflicting_metadata": "Conflicting plate records",
}


def _decimal(value):
    return language.label(f"{value:.2f}")


def _percent(share):
    return _decimal(share * 100) + "%"


def _value(value):
    if type(value) is int:
        return f"{language.label('Source')} {value}"
    return language.label(VALUES[value])


def _summary(items):
    cells = "".join(
        f"<div><dt>{escape(language.label(label))}</dt><dd>{count}</dd></div>"
        for label, count in items
    )
    st.html(language.Literal(f'<dl class="fv-source-readings">{cells}</dl>'))


def _bar(label, share, style):
    # Bars are decorative. Keep both numeric values and labels in reading order.
    return (
        f'<div class="fv-balance-bar {style}"><span>{escape(language.label(label))}</span>'
        f'<div aria-hidden="true"><div style="width:{100 * share:.5f}%"></div></div>'
        f"<strong>{escape(_percent(share))}</strong></div>"
    )


def _distribution(rows):
    items = []
    for row in rows:
        counts = language.message("Plates {} · Views {}", row["plates"], row["views"])
        rare = escape(language.label("Rare")) if row["rare"] else ""
        items.append(
            f'<li><div class="fv-balance-title"><strong>{escape(_value(row["value"]))}</strong>'
            f"<span>{escape(counts)}</span><strong>{rare}</strong></div>"
            + _bar("Plate share", row["plate_share"], "raw")
            + _bar("Proposed share", row["proposed_share"], "proposal")
            + "</li>"
        )
    st.html(language.Literal('<ol class="fv-balance-chart">' + "".join(items) + "</ol>"))


def _held(rows):
    items = []
    for row in rows:
        reasons = " · ".join(language.label(ISSUES[key]) for key in row["issues"])
        items.append(
            f'<li class="blocked"><strong>{escape(" + ".join(row["plates"]))}</strong>'
            f"<span>{escape(reasons)}</span><strong>{escape(', '.join(row['views']))}</strong></li>"
        )
    st.html(language.Literal('<ol class="fv-import-rows">' + "".join(items) + "</ol>"))


def _weights(rows):
    items = []
    for row in rows:
        metadata = " · ".join(_value(row[key]) for key in balance.AXES)
        plate = language.message("{} · Views {}", row["plates"][0], len(row["views"]))
        total = language.message(
            "Plate {} · Weight {}×", _percent(row["probability"]), _decimal(row["relative_weight"])
        )
        view = language.message("Per view {}", _percent(row["per_view_probability"]))
        items.append(
            f"<li><strong>{escape(plate)}</strong><span>{escape(metadata)}</span>"
            f"<span>{escape(total)}</span><strong>{escape(view)}</strong></li>"
        )
    st.html(
        language.Literal('<ol class="fv-label-rows fv-weight-rows">' + "".join(items) + "</ol>")
    )


def _reference(title, record):
    counts = " · ".join(f"{_value(term)} {n}" for term, n in record["defect_counts"].items())
    st.caption(
        language.message(
            "{} · Plates {} · Views {} · {}",
            language.label(title),
            record["plates"],
            record["views"],
            counts,
        )
    )


def _download(root, data, key):
    st.download_button(
        "Download balance report (JSON)",
        panel.evidence_download(root, json.dumps(data, indent=2, allow_nan=False).encode()),
        file_name=f"FactoryVision-practice-balance-{data['scope']}.json",
        mime="application/json",
        key=key,
        on_click="ignore",
    )


def review_import(root, samples, *, prefix):
    data = service.imported(samples)
    st.markdown("**Plate counts before balancing**")
    _summary(
        (
            ("Selected views", data["selected_views"]),
            ("Distinct plates", data["distinct_plates"]),
            ("Weighted plates", 0),
        )
    )
    st.info(
        "Imported examples have no development designation, finish or defect origin. "
        "Only counts and review reasons are available."
    )
    _held(data["unassigned"])
    _download(root, data, prefix + "-".join(sample.code for sample in samples))


def render(root):
    st.markdown("**Dataset Balancing**")
    st.caption(
        "Fictional plate records only. Compare development weights without drawing samples, "
        "changing labels or moving any plate."
    )
    axis = AXES[st.radio("Balance by", tuple(AXES), horizontal=True, key=PREFIX + "axis")]
    method = METHODS[
        st.radio("Weighting method", tuple(METHODS), horizontal=True, key=PREFIX + "method")
    ]
    repeats = st.toggle("Add four repeat views of P01", key=PREFIX + "repeats")
    data = service.report(axis=axis, method=method, repeats=repeats)
    dev = data["development"]
    _summary(
        (
            ("Weighted plates", dev["eligible_plates"]),
            ("Views on weighted plates", dev["eligible_views"]),
            ("Groups on hold", dev["held_groups"]),
            ("Rare categories", sum(r["rare"] for r in dev["distributions"][axis])),
        )
    )
    st.caption(
        "Moderate adjustment gives each plate a weight proportional to the inverse square root "
        "of its category count."
        if method == balance.MODERATE
        else "Each represented category receives an equal share. "
        "A single plate can carry a whole category."
    )
    st.caption(
        language.message(
            "Rare means fewer than {} plates here. Extra views share the same plate weight.",
            data["rare_below_plates"],
        )
    )
    _distribution(dev["distributions"][axis])
    first = next((row for row in dev["weighted"] if row["plates"] == ["P01"]), None)
    if first:
        st.info(
            language.message(
                "P01 · {} views · {} per plate · {} per view. Repeats never add a plate.",
                len(first["views"]),
                _percent(first["probability"]),
                _percent(first["per_view_probability"]),
            )
        )
    with st.expander("Effect on other distributions"):
        st.caption(
            "The same weights are shown from three other angles. Only one factor is balanced."
        )
        for title, other in AXES.items():
            if other != axis:
                st.markdown(f"**{title}**")
                _distribution(dev["distributions"][other])
    with st.expander("Weights by plate"):
        st.caption(
            "A weight of 1× is the uniform plate baseline. Percentages are rounded for display."
        )
        _weights(dev["weighted"])
    with st.expander("Excluded groups and review reasons"):
        _held(dev["held"])
    st.markdown("**Unchanged reference counts**")
    _reference("Calibration", data["calibration"])
    _reference("Evaluation", data["evaluation"])
    st.caption(
        "Reference counts never affect the weights. This exercise cannot authorize training "
        "or evaluation."
    )
    _download(root, data, PREFIX + "download_" + axis + method + str(repeats))
