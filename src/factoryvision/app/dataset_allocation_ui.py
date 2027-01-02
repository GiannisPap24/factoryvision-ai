"""Rehearse group assignments without admitting images or changing any study."""

import json
from html import escape

from factoryvision.app import dataset_analytics_ui, language
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app.localized import st
from factoryvision.inference import dataset_allocation as service
from factoryvision.inference import dataset_builder as ds

PREFIX = panel.PREFIX + "allocation_"
_LOCK = PREFIX + "lock"
REASONS = {
    "historical": "An observed test and its derivatives stay excluded.",
    "unknown": "Prior exposure is unknown.",
    "missing_capture": "Capture history is missing.",
    "unresolved": "Review evidence is incomplete.",
    "development_only": "Prior development exposure restricts the whole group to development.",
    "single": "One review is insufficient for independent evaluation.",
    "independence": "Two reviews agree, but reviewer independence is unverified.",
    "reserved": "Reserved for calibration before use.",
}
LINKS = {"plate": "Same plate", "capture": "Shared capture", "derivative": "Derived view"}


def _reasons(row):
    return " ".join(language.label(REASONS[k]) for k in row["reasons"])


def _counts(data):
    cards = []
    for role, numbers in data["counts"].items():
        groups = language.message("Groups · {}", numbers["groups"])
        totals = language.message("Plates {} · Views {}", numbers["plates"], numbers["views"])
        cards.append(
            f"<div><dt>{escape(language.label(role))}</dt><dd>"
            f"<strong>{escape(groups)}</strong>{escape(totals)}</dd></div>"
        )
    st.html(language.Literal('<dl class="fv-role-counts">' + "".join(cards) + "</dl>"))


def _rows(rows):
    items = []
    for row in rows:
        role = row.get("role", "Unassigned")
        style = "blocked" if role not in ds.SPLITS else "together"
        items.append(
            f'<li class="{style}"><strong>{escape(", ".join(row["views"]))}</strong>'
            f"<span>{escape(_reasons(row))}</span><strong>{escape(language.label(role))}</strong></li>"
        )
    st.html(
        language.Literal('<ol class="fv-import-rows fv-link-groups">' + "".join(items) + "</ol>")
    )


def _evidence(data):
    with st.expander("View links and review evidence"):
        for link in data["links"]:
            st.caption(
                language.message(
                    "{} ↔ {} · {}",
                    link["left"],
                    link["right"],
                    language.label(LINKS[link["reason"]]),
                )
            )
        items = []
        for view in data["views"]:
            identity = language.message(
                "Source {} · Plate {} · Capture {}", view["source"], view["plate"], view["capture"]
            )
            review = language.label(view["method"])
            if not view["resolved"]:
                review = language.label(REASONS["unresolved"])
            elif view["method"] == ds.TWO:
                review = language.label(
                    "Two independent reviews agree"
                    if view["independent_reviews"]
                    else REASONS["independence"]
                )
            details = f"{language.label(view['exposure'])} · {review}"
            items.append(
                f"<li><strong>{escape(view['code'])}</strong><span>{escape(identity)}</span>"
                f"<strong>{escape(details)}</strong></li>"
            )
        st.html(
            language.Literal(
                '<ol class="fv-import-rows fv-link-groups">' + "".join(items) + "</ol>"
            )
        )


def review_import(samples):
    data = service.imported(samples)
    st.info(
        language.message(
            "Views {} · Unassigned groups {}. The import cannot be locked.",
            data["selected_views"],
            len(data["groups"]),
        )
    )
    _rows(data["groups"])


def _start(plan):
    st.session_state.pop(_LOCK, None)
    for code, role in plan.items():
        st.session_state[PREFIX + code] = role


def _freeze(reviewed):
    current = {code: st.session_state[PREFIX + code] for code in reviewed}
    if current == reviewed:
        st.session_state[_LOCK] = service.lock(current)


def _edit(data, plan):
    if data["conflicts"]:
        st.warning(
            language.message(
                "Change the role of these groups before locking · {}", ", ".join(data["conflicts"])
            )
        )
    for role in data["missing_roles"]:
        st.warning(language.message("Assign at least one group to {}.", language.label(role)))
    st.button(
        "Load a valid example", key=PREFIX + "example", on_click=_start, args=(service.example(),)
    )
    for row in data["groups"]:
        if not row["editable"]:
            continue
        label = language.message("Assign together · {}", ", ".join(row["views"]))
        st.selectbox(label, ds.SPLITS, key=PREFIX + row["id"])
        if row["reasons"]:
            message = language.Literal(_reasons(row))
            if row["conflict"]:
                st.warning(message)
            else:
                st.caption(message)
    if data["can_lock"]:
        st.success("All three roles are represented. The practice plan can be locked.")
    st.button(
        "Lock practice plan",
        type="primary",
        key=PREFIX + "confirm",
        disabled=not data["can_lock"],
        on_click=_freeze,
        args=(plan,),
    )


def _receipt(root, snapshot):
    try:
        receipt = service.locked(snapshot)
    except ValueError:
        st.error("The practice lock no longer matches. Start a new exercise.")
        return
    data = receipt["plan"]
    st.success("Practice plan locked for this session. Start a new exercise to change the groups.")
    if st.toggle("Show locked plan analytics", key=PREFIX + "analytics"):
        dataset_analytics_ui.render(root, snapshot=snapshot, prefix=PREFIX + "analytics_")
        st.markdown("**Full locked plan**")
    _counts(data)
    _rows(data["groups"])
    _evidence(data)
    st.text(language.label("Plan SHA-256") + " · " + snapshot.digest)
    st.download_button(
        "Download locked practice plan (JSON)",
        panel.evidence_download(root, json.dumps(receipt, indent=2, allow_nan=False).encode()),
        file_name="FactoryVision-practice-allocation.json",
        mime="application/json",
        key=PREFIX + "download_" + snapshot.digest,
        on_click="ignore",
    )


def render(root):
    st.markdown("**Group allocation**")
    st.caption(
        "Fictional records only. Keep linked views together. Calibration and evaluation need "
        "unexposed groups. Evaluation also needs two independent reviews that agree."
    )
    if _LOCK in st.session_state:
        _receipt(root, st.session_state[_LOCK])
    else:
        plan = {
            key: st.session_state.setdefault(PREFIX + key, role)
            for key, role in service.draft().items()
        }
        data = service.report(plan)
        st.markdown("**Proposed roles**")
        _counts(data)
        _edit(data, plan)
        with st.expander("Reserved and excluded groups"):
            _rows([r for r in data["groups"] if not r["editable"]])
        _evidence(data)
    st.caption(
        "The lock records a practice choice only. It cannot establish independence or authorize "
        "training, calibration or evaluation. Leaving this task clears it."
    )
    st.button(
        "Start a new allocation exercise",
        key=PREFIX + "restart",
        on_click=_start,
        args=(service.draft(),),
    )
