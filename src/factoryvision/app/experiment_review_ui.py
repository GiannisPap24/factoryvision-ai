"""Session-scoped comparison and portable reviews of generated geometry only."""

import json
from html import escape
from io import BytesIO

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.domain import experiment_lab as shapes
from factoryvision.inference import experiment_review as review

MODE = "Experiment review"
PREFIX = panel.PREFIX + "lab_review_"
NAMES = {"standard": "Standard", "slender": "Elongated", "expanded": "Extended"}


def _name(row):
    return language.Literal(f"{language.label(NAMES[row['strategy']])} {row['limit']}")


def _mean(ppm, *, signed=False):
    value = format(ppm / shapes.UNIT, "+.6f" if signed else ".6f")
    return language.Literal(value.replace(".", ",") if language.greek() else value)


def _match(row, family):
    item = row["validation"][family]
    return language.Literal(f"{item['matches']} / {item['views']}")


def _calls(row):
    return row["development_iou_calls"] + row["validation_iou_calls"]


def _comparison(data):
    versions = {row["key"]: row for row in data["versions"]}
    pairs = data["comparisons"]
    if not pairs:
        st.info("Add another shape search with the same strategy or limit to compare results.")
        return

    labels = []
    for pair in pairs:
        left, right = versions[pair["reference"]], versions[pair["candidate"]]
        labels.append(language.Literal(f"{_name(left)} → {_name(right)}"))

    index = st.selectbox(
        "Compare two settings",
        range(len(pairs)),
        format_func=labels.__getitem__,
        key=PREFIX + "pair_" + data["report_sha256"],
    )
    pair = pairs[index]
    left, right = versions[pair["reference"]], versions[pair["candidate"]]
    st.caption(
        "Only the strategy changes. The number after each name is the shape limit."
        if pair["changed"] == "strategy"
        else "Only the shape limit changes. A search may stop before that limit."
    )
    cards = []
    for family, title in (
        ("overall", "All views"),
        ("scratch", "Scratches"),
        ("compact", "Compact marks"),
    ):
        changes = pair["by_family"][family]
        cards.append(
            f"<div><dt>{escape(language.label(title))}</dt>"
            f"<dd><strong>{_match(left, family)} → {_match(right, family)}</strong></dd>"
            f"<dd>{escape(language.label('Gained'))} <b>{changes['gained']}</b></dd>"
            f"<dd>{escape(language.label('Lost'))} <b>{changes['lost']}</b></dd>"
            f"<dd>{escape(language.label('Mean IoU change'))} "
            f"<b>{_mean(changes['delta_mean_ppm'], signed=True)}</b></dd></div>"
        )
    st.html(language.Literal('<dl class="fv-lab-results">' + "".join(cards) + "</dl>"))
    st.caption(
        "Gains and losses count views crossing IoU 0.50. Mean IoU change is the second value "
        "minus the first."
    )
    low, high = pair["omit_one_parent_delta_mean_ppm"]
    st.write(
        language.message(
            "Mean IoU change with one pair omitted · {} to {}",
            _mean(low, signed=True),
            _mean(high, signed=True),
        )
    )
    st.caption(
        "Each check omits both orientations of one of the 12 generated examples. "
        "This range shows sensitivity to individual examples. It is not a confidence interval."
    )
    st.table(
        [
            {
                "Setting": _name(row),
                "Shapes used": row["used"],
                "IoU calculations": _calls(row),
            }
            for row in (left, right)
        ]
    )
    st.caption("Counts cover one search and validation pass. Runtime and memory are unmeasured.")


def _history(data):
    with st.expander("Completed shape settings"):
        st.table(
            [
                {
                    "Setting": _name(row),
                    "Matches": _match(row, "overall"),
                    "Mean IoU": _mean(row["validation"]["overall"]["mean_ppm"]),
                }
                for row in data["versions"]
            ]
        )
        st.caption(
            "Each setting appears once, even when run individually and in a group. "
            "Return to Shape search to reopen the original versions."
        )
        for source in data["sources"]:
            name = NAMES.get(source["selection"], "Compare all three")
            st.caption(
                language.message(
                    "{} · limit {} · {}",
                    language.label(name),
                    source["budget"],
                    source["report_sha256"][:10],
                )
            )


def _exports(root, data, payload):
    digest = data["report_sha256"]
    st.caption("Report digest · SHA-256")
    st.text(language.Literal(digest))
    st.caption(
        "Keep this digest separately to reopen the JSON. Both files include every completed "
        "setting and comparison. Changing dataset task or signing out clears the session."
    )
    with st.container(horizontal=True):
        for label, ext, mime, body in (
            ("Save review (JSON)", "json", "application/json", payload),
            ("Save summary (Markdown)", "md", "text/markdown", review.markdown(data)),
        ):
            st.download_button(
                label,
                panel.evidence_download(root, body),
                file_name=f"FactoryVision-shapes-{digest[:10]}.{ext}",
                key=PREFIX + ext + digest,
                mime=mime,
                on_click="ignore",
            )


def _open(book):
    with st.expander("Reopen a saved review"):
        st.caption(
            "Use only a generated shape review (JSON, up to 128 KiB) and its separately "
            "recorded digest. The app rebuilds every setting before opening it."
        )
        with st.form(PREFIX + "open", clear_on_submit=True, enter_to_submit=False):
            upload = st.file_uploader(
                "Saved shape review", type="json", key=PREFIX + "file", max_upload_size=1
            )
            # Allow an extra character so an overlong paste cannot become a valid digest.
            expected = st.text_input("Saved review SHA-256", key=PREFIX + "expected", max_chars=65)
            if not st.form_submit_button("Verify and reopen"):
                return
        try:
            if upload is None:
                raise ValueError("Missing review.")
            restored, _ = review.reproduce(upload, expected)
        except (ValueError, OSError, MemoryError):
            st.warning("Review did not reproduce. Check the original JSON and its separate digest.")
            return
        book.update(restored)
        st.rerun()


def render(root, book, clear):
    st.caption(
        "Generated boxes only. Compare three shape strategies at limits of 5, 10 and 15. "
        "No models are trained or evaluated."
    )
    complete = st.button("Run all nine settings", key=PREFIX + "run", type="primary")
    if not book and not complete:
        st.info("Run the nine settings together, finish a shape search or reopen a saved review.")
        _open(book)
        return
    try:
        data = review.build(book, complete=complete)
        payload = json.dumps(data, indent=2, sort_keys=True).encode()
        rebuilt, data = review.reproduce(BytesIO(payload), data["report_sha256"])
    except (ValueError, TypeError, KeyError, OSError, MemoryError):
        st.warning("Could not verify the session. No comparison or download is available.")
    else:
        book.update(rebuilt)
        st.success(
            language.message(
                "{} of 9 settings reproduced · {} matched comparisons",
                len(data["versions"]),
                len(data["comparisons"]),
            )
        )
        _comparison(data)
        _history(data)
        _exports(root, data, payload)
        st.caption(
            "To open a different review, save this JSON and digest first. "
            "Clear session versions to show the reopen form."
        )
    st.button("Clear session versions", key=PREFIX + "clear", on_click=clear)
