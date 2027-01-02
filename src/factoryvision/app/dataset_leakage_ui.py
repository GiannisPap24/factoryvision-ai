"""Show generated links and explain the consequences of splitting related views."""

import json
from html import escape

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import dataset_leakage as leakage

PREFIX = panel.PREFIX + "leakage_"
REASONS = {
    "same_part": "Same physical part",
    "opposite_faces": "Opposite faces",
    "shared_capture": "Same capture sequence",
    "adjacent_frames": "Consecutive frames",
    "exact_pixels": "Identical pixels",
    "exact_crop": "Exact crop",
    "near_pixels": "Similar pixels · Review needed",
}


def _summary(summary):
    counts = (
        ("Selected views", summary["views"]),
        ("Linked pairs", summary["linked_pairs"]),
        ("Pairs across sources", summary["cross_source_pairs"]),
        ("Groups crossing splits", summary["conflicting_groups"]),
    )
    cells = "".join(
        f"<div><dt>{escape(language.label(label))}</dt><dd>{count}</dd></div>"
        for label, count in counts
    )
    st.html(language.Literal(f'<dl class="fv-source-readings">{cells}</dl>'))
    st.caption(
        language.message(
            "{} pairs checked · {} groups including single views. "
            "A missing link does not prove independence.",
            summary["pairs_checked"],
            summary["groups"],
        )
    )


def _side(row, image):
    st.markdown(
        language.message(
            "**{}** · Source {} · Parent {} · Face {}",
            row["code"],
            row["source"],
            row["parent"],
            row["face"],
        )
    )
    with st.container(width=image.width):
        st.image(
            image,
            width="stretch",
            output_format="PNG",
            alt=language.message("Generated comparison view {}", row["code"]),
        )
    st.caption(
        language.message(
            "Part {} · Capture {} · Frame {} · {} × {} px",
            row["part"],
            row["capture"],
            row["frame"],
            row["width"],
            row["height"],
        )
    )
    st.text(language.label(row["simulated_split"]))


def _compare(data, images, rows, key):
    choices = {f"{link['left']} ↔ {link['right']}": link for link in data["links"]}
    if not choices:
        st.info("No linked pairs in this selection. Only the imported views were checked.")
        return

    descriptions = {}
    for pair, link in choices.items():
        visual = link["visual"]
        reason = visual["kind"] if visual else link["provenance"][-1]
        descriptions[pair] = language.Literal(f"{pair} · {language.label(REASONS[reason])}")

    pair = st.selectbox(
        "Compare linked views", choices.keys(), format_func=descriptions.__getitem__, key=key
    )
    link = choices[pair]
    members = next(group["members"] for group in data["groups"] if link["left"] in group["members"])
    st.caption(language.message("Keep together · {}", " + ".join(members)))
    for column, code in zip(st.columns(2), (link["left"], link["right"]), strict=True):
        with column:
            _side(rows[code], images[code])

    visual = link["visual"]
    if not visual:
        st.info(
            language.message(
                "Provenance · {}",
                " · ".join(language.label(REASONS[r]) for r in link["provenance"]),
            )
        )
    elif visual["kind"] == "exact_crop":
        st.info(
            language.message(
                "{} matches a rectangle in {} at x = {}, y = {} px from the top left.",
                visual["crop"],
                visual["inside"],
                *visual["offset_xy"],
            )
        )
    elif visual["kind"] == "near_pixels":
        st.info(
            language.message(
                "Largest RGB channel difference · {} of 255. Review limit · {}. "
                "Keep the pair together pending review.",
                visual["max_channel_delta"],
                data["max_channel_delta"],
            )
        )
    else:
        st.info(
            "The dimensions and every decoded RGB value match, "
            "even with different file compression."
        )


def _groups(data, rows):
    items = []
    for group in data["groups"]:
        codes = group["members"]
        splits = dict.fromkeys(language.label(rows[code]["simulated_split"]) for code in codes)
        status = "Split conflict" if group["crosses_split"] else "One split"
        style = "blocked" if group["crosses_split"] else "together"
        items.append(
            f'<li class="{style}"><strong>{escape(" + ".join(codes))}</strong>'
            f"<span>{escape(' / '.join(splits))}</span>"
            f"<strong>{escape(language.label(status))}</strong></li>"
        )
    with st.expander("All groups and simulated splits"):
        st.html(
            language.Literal(
                '<ol class="fv-import-rows fv-link-groups">' + "".join(items) + "</ol>"
            )
        )


def render(root, samples=None, *, prefix=PREFIX):
    st.markdown("**Duplicate and Leakage Detection**")
    st.caption(
        "Practice with 12 generated views and four extra examples. "
        "This simulation never assigns study splits."
        if samples is None
        else "Only confirmed views from this practice session are regenerated. "
        "No study splits are assigned."
    )
    grouped = st.toggle("Keep linked views together", key=prefix + "grouped")
    data, images = leakage.inspect(samples, grouped=grouped)
    _summary(data["summary"])
    if data["layout_status"] == "blocked":
        st.warning("Blocked · Related views cross splits. Turn on grouping to compare the layouts.")
    else:
        st.info("No crossing detected in this simulation. Independent review is still required.")
    rows = {row["code"]: row for row in data["rows"]}
    scope = "-".join(rows)
    _compare(data, images, rows, prefix + "pair_" + scope)
    _groups(data, rows)
    st.caption(
        "The report covers the entire selection, including indirect links. No images are exported."
    )
    st.download_button(
        "Download leakage report (JSON)",
        panel.evidence_download(root, json.dumps(data, indent=2).encode()),
        file_name=f"FactoryVision-practice-leakage-{data['simulation']}.json",
        mime="application/json",
        key=prefix + "download_" + scope + data["simulation"],
        on_click="ignore",
    )
