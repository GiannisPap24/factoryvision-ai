"""Source and common labels side by side for the 5K synthetic rehearsal."""

import json
from html import escape

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.domain import label_harmonization as mapping
from factoryvision.inference import dataset_labels
from factoryvision.inference.dataset_examples import SAMPLES

PREFIX = panel.PREFIX + "labels_"
ALL = "All sources"
CATEGORIES = {
    mapping.SCRATCH: "Scratch",
    mapping.OTHER: "Other defect",
    mapping.IMPURITY: "Surface impurity",
    mapping.MIXED: "Multiple findings",
    mapping.UNKNOWN: "Unknown",
    mapping.CLEAR: "Reported clear",
}
TERMS = {
    "scratch": "Scratch",
    "dent": "Dent",
    "bump": "Raised bump",
    "water_stain": "Water stain",
    "contamination": "Contamination",
    "reported_clear": "Reported clear",
    None: "Unmapped",
}
GUIDANCE = {
    "unknown_vocabulary": "Confirm the source and dictionary revision before mapping.",
    "unknown_code": "Request the definition of the unknown code. Do not infer it from its name.",
    "text_mismatch": "The wording differs from the dictionary. Check the original release.",
    "ambiguous": "The wording is too broad. Ask the annotator which mark was intended.",
    "missing": "The source has no label for this view. Check the original annotation record.",
    "repeated": "The same term appears more than once. Verify the number of distinct marks.",
    "conflict": "A clear label conflicts with a finding. Reconcile both entries before use.",
    "multiple": "Review each finding separately. Keep every original label for this view.",
    "clear_claim": "The source reports a clear view. Verify possible missed scratches separately.",
}


def _summary(summary):
    counts = (
        ("Selected views", summary["views"]),
        ("Distinct parents", summary["distinct_parents"]),
        ("Views needing review", summary["label_review_required"]),
    )
    cells = "".join(
        f"<div><dt>{escape(language.label(label))}</dt><dd>{count}</dd></div>"
        for label, count in counts
    )
    st.html(language.Literal(f'<dl class="fv-source-readings">{cells}</dl>'))


def _original(label):
    return f"{label['original_code']} · {label['original_text']}"


def _list(rows):
    # Raw source wording stays unchanged in both locales. Never render uploaded fields.
    items = []
    for row in rows:
        flagged = row["label_review_required"]
        status = language.label("Review labels" if flagged else "Direct match")
        original = " + ".join(_original(label) for label in row["labels"])
        category = language.label(CATEGORIES[row["category"]])
        info = language.message(
            "{} · Source {} / {}", row["sample"], row["source"], row["source_revision"]
        )
        style = "review" if flagged else "direct"
        items.append(
            f'<li class="{style}"><strong>{escape(info)}</strong>'
            f"<span>{escape(original or language.label('Missing label'))}</span>"
            f"<span>{escape(category)}</span><strong>{escape(status)}</strong></li>"
        )
    st.markdown("**Original labels → Common category**")
    st.html(language.Literal('<ol class="fv-label-rows">' + "".join(items) + "</ol>"))


def _detail(rows, key):
    choices = {row["sample"]: row for row in rows}
    code = st.selectbox("Inspect label mapping", choices.keys(), key=key)
    row = choices[code]
    st.caption(
        language.message(
            "Source {} / {} · Parent {} · View {}",
            row["source"],
            row["source_revision"],
            row["parent"],
            row["view"],
        )
    )
    for label in row["labels"]:
        st.text(language.Literal(f"{_original(label)} → {language.label(TERMS[label['term']])}"))
    if row["issues"]:
        for issue in row["issues"]:
            st.info(GUIDANCE[issue])
    else:
        st.caption("The original code and wording match this source revision.")
    st.caption(
        "A scratch is explicitly listed. The part still requires human assessment."
        if row["scratch_evidence"] == "mentioned"
        else "Scratch absence has not been established."
    )


def render(root, samples=SAMPLES, *, prefix=PREFIX):
    st.markdown("**Label Harmonization**")
    st.caption(
        language.message(
            "Mapping v{} · Fictional labels for practice. No image analysis, "
            "scratch negatives or part decisions.",
            mapping.VERSION,
        )
    )
    sources = sorted({sample.source for sample in samples})
    left, right = st.columns(2)
    source = left.selectbox("Label source", (ALL, *sources), key=prefix + "source")
    review_only = right.toggle("Only views needing review", key=prefix + "review")
    data = dataset_labels.report(
        samples, source=None if source == ALL else source, review_only=review_only
    )
    _summary(data["summary"])
    rows = data["rows"]
    if not rows:
        st.info("No labels match this filter. Show all labels to see the other views.")
        return
    scope = "-".join(row["sample"] for row in rows)
    _detail(rows, prefix + "view_" + scope)
    _list(rows)
    st.caption(
        "The JSON includes only the views shown, original wording and mapping rules version."
    )
    st.download_button(
        "Download label mapping (JSON)",
        panel.evidence_download(root, json.dumps(data, indent=2).encode()),
        file_name=f"FactoryVision-practice-labels-v{mapping.VERSION}.json",
        mime="application/json",
        key=prefix + "download_" + scope + str(source) + str(review_only),
        on_click="ignore",
    )
