"""One study, one public source and one purpose per report. No private inputs."""

import json
from collections import Counter
from html import escape

from factoryvision.app import aluminium_report, language
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import eligibility_report as sheet
from factoryvision.app.localized import st
from factoryvision.domain import dataset_eligibility as evidence
from factoryvision.domain import dataset_sources

PREFIX = panel.PREFIX + "eligibility_"
SOURCE = PREFIX + "source"
PURPOSE = PREFIX + "purpose"
ROLE = PREFIX + "owner"


def _checks(report):
    checks = report["checks"]
    counts = Counter(c["owner"] for c in checks.values())
    all_roles = aluminium_report.ALL
    # The browser retains the selected label across purpose changes. Keep the
    # changing count in the live summary below, outside the option identity.
    roles = {all_roles: all_roles, **sheet.ROLES}
    owner = st.selectbox("Responsible role", roles.keys(), format_func=roles.__getitem__, key=ROLE)
    selected = len(checks) if owner == all_roles else counts[owner]
    st.caption(language.message("Showing {} of {} open checks", selected, len(checks)))
    for n, (name, row) in enumerate(checks.items(), 1):
        if owner != all_roles and row["owner"] != owner:
            continue
        title = language.label(sheet.TITLES[name])
        role = language.label(sheet.ROLES[row["owner"]])
        with st.expander(language.Literal(f"{n:02d} · {title} · {role}"), expanded=selected == 1):
            st.markdown(language.message("**Needed** · {}", language.label(row["needed"])))
            st.write(language.message("Known · {}", language.label(row["known"])))
            st.caption(language.message("Evidence · {}", " / ".join(row["references"])))
    with st.expander("Evidence references"):
        for code, ref in report["references"].items():
            st.text(language.Literal(f"{code}  {ref}"))


def _exports(root, report):
    source, purpose = report["source"], report["purpose"]
    greek = language.greek()
    locale = "el" if greek else "en"
    key = f"{source}-{purpose}"
    name = "FactoryVision-eligibility-" + key
    st.caption(
        "Both files include every check for this source and purpose. "
        "The role filter only changes this view."
    )
    left, right = st.columns(2)
    left.download_button(
        "Download report (PDF)",
        panel.evidence_download(root, sheet.render(source, purpose, greek=greek)),
        file_name=f"{name}-{locale}.pdf",
        mime="application/pdf",
        width="stretch",
        key=PREFIX + "pdf_" + key + "_" + locale,
        on_click="ignore",
    )
    right.download_button(
        "Download report (JSON)",
        panel.evidence_download(root, json.dumps(report, indent=2, sort_keys=True).encode()),
        file_name=name + ".json",
        mime="application/json",
        width="stretch",
        key=PREFIX + "json_" + key,
        on_click="ignore",
    )


def render(root):
    catalog = dataset_sources.report()["sources"]
    names = {key: row["provider"] for key, row in catalog.items()}
    st.markdown(language.message("**Proposed study** · {}", evidence.STUDY))
    st.caption(sheet.QUESTION)
    left, right = st.columns(2)
    source = left.selectbox("Source", names.keys(), format_func=names.__getitem__, key=SOURCE)
    purpose = right.selectbox(
        "Study purpose",
        evidence.PURPOSES.keys(),
        format_func=lambda key: evidence.PURPOSES[key][0],
        key=PURPOSE,
    )
    report = evidence.report(source, purpose)
    item = report["identity"]
    st.warning(
        language.message(
            "{} · {}",
            language.label(sheet.DECISION),
            language.message("All {} checks remain unverified.", report["open_checks"]),
        )
    )
    metrics = (
        ("Open checks", report["open_checks"]),
        ("Responsible roles", len({row["owner"] for row in report["checks"].values()})),
        ("Evidence scope", language.label(sheet.DEPTH[report["evidence_depth"]])),
    )
    cells = "".join(
        f"<div><dt>{escape(language.label(label))}</dt><dd>{escape(str(value))}</dd></div>"
        for label, value in metrics
    )
    st.html(language.Literal(f'<dl class="fv-source-readings">{cells}</dl>'))
    st.write(language.Literal(f"{item['title']} · {item['identifier']}"))
    st.caption(language.message("Registry review · {}", report["registry_date"]))
    if report["dossier_date"]:
        st.caption(language.message("Dossier review · {}", report["dossier_date"]))
    st.markdown(language.message("**Open issue** · {}", language.label(item["issue"])))
    st.write(item["next_step"])
    purpose_check = report["checks"]["purpose"]
    st.info(
        language.message(
            "{} · {}",
            language.label(sheet.ROLES[purpose_check["owner"]]),
            language.label(purpose_check["needed"]),
        )
    )
    st.caption(sheet.LIMITS)
    st.caption(
        "Practice results, document codes and reproducible files cannot establish "
        "independent acquisition."
    )
    _exports(root, report)
    _checks(report)
    return source
