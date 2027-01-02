"""Source reconciliation for synthetic examples, a verified exercise or a confirmed import."""

import json
from hashlib import sha256
from html import escape

from factoryvision.app import dataset_labels_ui, language
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app.localized import st
from factoryvision.domain import analytics
from factoryvision.inference import dataset_analytics as service

PREFIX = panel.PREFIX + "analytics_"
FIELDS = {
    "source": ("Source", "All sources"),
    "role": ("Role", "All roles"),
    "focus": ("View selection", "All views"),
    "session": ("Capture session", "All sessions"),
    "lot": ("Lot", "All lots"),
    "category": ("Finding type", "All categories"),
}
FOCUS = {
    "unresolved": "Unresolved groups",
    "historical": "Historical test groups",
    "label_review": "Views needing review",
    "variants": "Synthetic variants",
    "originals": "Original views",
}
ISSUES = {
    "unknown": "Unknown prior exposure",
    "historical": "Historical test",
    "unresolved": "Review evidence is incomplete.",
    "unassigned": "Unassigned",
}
METRICS = {
    "plates": "Distinct plates",
    "views": "Selected views",
    "sessions": "Capture sessions",
    "lots": "Production lots",
    "unresolved_groups": "Unresolved groups",
    "variant_views": "Synthetic variants",
}
SCOPES = {
    "fictional_example": (
        "Fixed example from the group exercise. Session, lot and label records are fictional."
    ),
    "locked_exercise": (
        "Your locked practice plan. Session, lot and label details come from a separate "
        "fictional log."
    ),
    "unassigned_practice_views": (
        "Confirmed practice views only. Sessions, lots and variant history are unavailable. "
        "All groups remain unassigned."
    ),
}


def _name(key, value):
    if value == "":
        return FIELDS[key][1]
    if key == "category":
        return dataset_labels_ui.CATEGORIES[value]
    if key == "focus":
        return FOCUS[value]
    if key == "source":
        return language.Literal(f"{language.label('Source')} {value}")
    return value


def _reset(prefix):
    # Explicitly send the default value back to every mounted browser control.
    for key in FIELDS:
        if prefix + key in st.session_state:
            st.session_state[prefix + key] = ""


def _filters(ledger, prefix):
    options = analytics.options(ledger.rows)
    keys = [k for k in FIELDS if options[k] and (k != "role" or len(options[k]) > 1)]
    selected = {}
    for start in range(0, len(keys), 3):
        part = keys[start : start + 3]
        for col, key in zip(st.columns(len(part)), part, strict=True):
            labels = {v: _name(key, v) for v in ("", *options[key])}
            selected[key] = (
                col.selectbox(
                    FIELDS[key][0], list(labels), format_func=labels.__getitem__, key=prefix + key
                )
                or None
            )
    st.button(
        "Reset analytics filters",
        key=prefix + "reset",
        on_click=_reset,
        args=(prefix,),
        disabled=not any(selected.values()),
    )
    return analytics.Filters(**selected)


def _metrics(data):
    cells = []
    for key, title in METRICS.items():
        value = data["totals"][key]
        text = language.label("Unavailable") if value is None else str(value)
        css = ' class="missing"' if value is None else ""
        cells.append(
            f"<div><dt>{escape(language.label(title))}</dt><dd{css}>{escape(text)}</dd></div>"
        )
    st.html(language.Literal('<dl class="fv-analytics-metrics">' + "".join(cells) + "</dl>"))


def _chart(title, pairs, total):
    bars = []
    for name, count in pairs:
        percent = count * 100 / total
        share = language.label(f"{percent:.1f}") + "%"
        bars.append(
            f"<li><span>{escape(name)}</span><strong>{count} · {escape(share)}</strong>"
            f'<div aria-hidden="true"><div style="width:{percent:.5f}%"></div></div></li>'
        )
    st.html(
        language.Literal(
            f'<section class="fv-analytics-chart"><h4>{escape(language.label(title))}</h4>'
            f"<ol>{''.join(bars)}</ol></section>"
        )
    )


def _source_comparison(data):
    items = []
    for row in data["sources"]:
        name = _name("source", row["value"])
        sizes = language.message("Plates {} · Views {}", row["plates"], row["views"])
        sessions = ""
        if row["sessions"] is not None:
            sessions = language.message("Sessions {} · Lots {}", row["sessions"], row["lots"])
        items.append(
            f"<li><strong>{escape(name)}</strong><span>{escape(sizes)}</span>"
            f"<span>{escape(sessions)}</span></li>"
        )
    st.markdown("**Source comparison**")
    st.html(
        language.Literal('<ol class="fv-import-rows fv-link-groups">' + "".join(items) + "</ol>")
    )
    if data["shared_plates"]:
        st.info(
            language.message(
                "Source counts add up to {} plates. Counting shared plates once gives {} "
                "distinct plates. Shared IDs · {}",
                data["plate_counts_by_source_sum"],
                data["totals"]["plates"],
                ", ".join(map(str, data["shared_plates"])),
            )
        )
    elif len(data["sources"]) > 1:
        st.caption("No shared plate IDs in this selection. This does not establish independence.")


def _details(data):
    items = []
    for row in data["rows"]:
        title = language.message("{} · Plate {}", row["code"], row["plate"])
        context = [
            _name("source", row["source"]),
            f"{language.label('Group')} {row['group']}",
        ]
        if row["session"] is not None:
            context.extend([row["session"], row["lot"]])
        details = [
            language.label(dataset_labels_ui.CATEGORIES[row["category"]]),
            language.label(row["role"]),
        ]
        if row["issue"] and row["issue"] != "unassigned":
            details.append(language.label(ISSUES[row["issue"]]))
        if row["label_review"]:
            details.append(language.label("Check label"))
        if row["variant"]:
            details.append(language.message("Variant of {}", row["derived_from"]))
        style = ' class="review"' if row["issue"] or row["label_review"] else ""
        items.append(
            f"<li{style}><strong>{escape(title)}</strong><span>{escape(' · '.join(context))}</span>"
            f"<span>{escape(' · '.join(details))}</span></li>"
        )
    with st.expander("Inspect selected records"):
        st.html(
            language.Literal(
                '<ol class="fv-label-rows fv-analytics-rows">' + "".join(items) + "</ol>"
            )
        )


def render(root, *, snapshot=None, samples=None, prefix=PREFIX):
    if snapshot is not None:
        ledger = service.locked(snapshot)
    elif samples is not None:
        ledger = service.imported(samples)
    else:
        ledger = service.example()
    st.markdown("**Dataset Analytics Dashboard**")
    st.caption(SCOPES[ledger.scope])
    data = ledger.report(_filters(ledger, prefix))
    total = data["totals"]
    st.markdown(
        language.message(
            "**Views · {} / {} · Groups · {}**",
            total["views"],
            data["ledger_views"],
            total["groups"],
        )
    )
    if not total["views"]:
        st.info("No views match these filters. Reset the filters to see the full exercise.")
        return
    _metrics(data)
    if data["partial_groups"]:
        st.caption(
            language.message(
                "Only part of these groups is visible · {}. Restrictions still apply to "
                "the entire group.",
                ", ".join(data["partial_groups"]),
            )
        )
    _source_comparison(data)
    st.caption(
        "Bars show the share of selected views. Repeated views can belong to the same plate."
    )
    charts = [
        (
            "Views by finding",
            [
                (language.label(_name("category", row["value"])), row["views"])
                for row in data["categories"]
            ],
        )
    ]
    if samples is None:
        charts.insert(
            0,
            (
                "Views by role",
                [(language.label(row["value"]), row["views"]) for row in data["roles"]],
            ),
        )
    else:
        charts.insert(
            0,
            (
                "Views by source",
                [(_name("source", row["value"]), row["views"]) for row in data["sources"]],
            ),
        )
    for col, (title, pairs) in zip(st.columns(2), charts, strict=True):
        with col:
            _chart(title, pairs, total["views"])
    st.markdown("**Review queue**")
    st.write(
        language.message(
            "Unresolved groups {} · Historical test groups {} · Views needing label review {}",
            total["unresolved_groups"],
            total["historical_groups"] if samples is None else language.label("Unavailable"),
            total["label_review_views"],
        )
    )
    if samples is None:
        st.caption(
            "Unresolved groups have unknown exposure or incomplete review evidence. "
            "Historical tests stay excluded. Label review is counted separately."
        )
    else:
        st.caption("Test history is unknown. A mapped label does not clear a group for use.")
    _details(data)
    payload = json.dumps(data, indent=2, allow_nan=False).encode()
    st.download_button(
        "Download filtered analytics (JSON)",
        panel.evidence_download(root, payload),
        key=prefix + "download_" + sha256(payload).hexdigest(),
        file_name=f"FactoryVision-practice-analytics-{data['scope']}.json",
        mime="application/json",
        on_click="ignore",
    )
