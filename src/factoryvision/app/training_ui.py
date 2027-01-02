"""5K.2. Keep public planning and measured synthetic checks on separate screens."""

import json
from html import escape

from factoryvision.app import dataset_labels_ui, language
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app.localized import st
from factoryvision.domain import training_sources as sources
from factoryvision.inference import (
    training_benchmark,
    training_cpu,
    training_dataset,
    training_examples,
    training_intake,
    training_overlap,
)

PREFIX = panel.PREFIX + "training_"
PLAN, CHECK = "Source plan", "Quality rehearsal"
CASES = {
    "grouped": "Related views kept together",
    "crossing": "Copies across splits",
    "separate": "Two inventories",
    "bridge": "Links across sources",
    "quality": "Damaged view and missing parent",
}
ROUTES = {
    "zenodo": "After approval, the separate download tool checks the published size and "
    "checksum. Keep the receipt and confirm the digest independently.",
    "local_stream": "After approval, obtain version 2 from the publisher. Use the local "
    "tool with a separate size and SHA-256 record. Keep credentials outside FactoryVision.",
    "review_only": "Review only. This source has no acquisition route.",
}


def _counts(values):
    rows = "".join(
        f"<div><dt>{escape(language.label(label))}</dt><dd>{escape(str(value))}</dd></div>"
        for label, value in values
    )
    st.html(language.Literal(f'<dl class="fv-source-readings">{rows}</dl>'))


def _plan():
    short_names = {
        sources.SYNTH: "Kaggle · Synthetic Metal",
        "chukyo": "Chukyo University",
        "fraunhofer": "Fraunhofer ITWM",
    }
    key = st.selectbox(
        "Development source",
        sources.SOURCE_IDS,
        key=PREFIX + "source",
        format_func=lambda source: language.Literal(
            short_names.get(source) or sources.record(source).title
        ),
    )
    plan = sources.plan(key)
    row = plan["record"]
    with st.container(border=True, gap="small"):
        st.markdown(language.Literal(f"**{row['title']}**"))
        st.caption(language.Literal(f"{row['provider']} · {row['release']}"))
        heading = (
            "**Open issue** · {}" if row["route"] == "review_only" else "**Proposed use** · {}"
        )
        st.markdown(language.message(heading, language.label(row["scope"])))
        count = row["images"]
        images = language.label("Unknown") if count is None else language.label(f"{count:,}")
        st.caption(
            language.message(
                "Reported images · {}   /   Listed licence · {}",
                images,
                row["licence"] or language.label("Unverified"),
            )
        )
        st.write(row["limitation"])
        if row["route"] == "review_only":
            st.warning(ROUTES[row["route"]])
        else:
            st.info(ROUTES[row["route"]])
            st.caption(
                "Keep the creator, release, licence and changes with the receipt. "
                "A matching file remains in quarantine."
            )
            with st.expander("Receipt and expiry checks"):
                st.write(
                    "Agree a retention period of 1–30 days before receipt. Keep the receipt "
                    "digest and an independent archive digest separately."
                )
                st.caption(
                    "The offline custody check compares coded declarations. At expiry, stop "
                    "and refer the batch to the custodian. No files are removed by this check."
                )
    with st.expander("Public record and terms"):
        st.text(language.Literal(row["reference"]))
        if plan["licence_reference"]:
            st.text(language.Literal(plan["licence_reference"]))
        if key == sources.CR7:
            st.text(language.Literal(f"{sources.CR7_BYTES} bytes · MD5 {sources.CR7_MD5}"))
        st.caption(
            "Source terms and counts are publisher statements. Check provenance, "
            "rights and overlap before use. This screen makes no network requests."
        )
    return key, plan, "Download source plan (JSON)"


def _practice():
    case = st.selectbox(
        "Generated scenario", CASES.keys(), format_func=CASES.__getitem__, key=PREFIX + "case"
    )
    if case in training_overlap.CASES:
        data = training_overlap.rehearse(case)
        st.caption(
            "Two invented inventories of ten rows each. Numbers are local to each source. "
            "The links are simulated."
        )
        _counts(
            (
                ("Shared pixel digests", data["distinct_shared_pixels"]),
                ("Linked views", sum(data["linked_rows"].values())),
                ("Groups crossing splits", data["crossing_groups"]),
            )
        )
        if data["status"] == "HOLD":
            st.warning(
                "Hold both sources. A copy, a shared session and a derivative link "
                "connect four views across training and validation."
            )
        else:
            st.info(
                "No links found in this exercise. Check provenance and prior use "
                "separately before drawing conclusions."
            )
        return case, data, "Download practice check (JSON)"
    data = training_intake.rehearse(case)
    issues = data["findings"]
    st.caption("Generated views only. Results do not describe a public dataset.")
    _counts(
        (
            ("Selected views", data["rows"]),
            ("Linked groups", data["groups"]),
            ("Groups crossing splits", issues["crossing_groups"]),
        )
    )
    _counts(
        (
            ("Repeated pixels", issues["pixel_copies"]),
            ("Size flags", issues["dimension_flags"]),
            ("Flat images", issues["flat_images"]),
        )
    )
    if case == "crossing":
        st.warning(
            "Hold both sets. Review copies, crops and related captures together. "
            "Do not move a single view to repair a group."
        )
    elif case == "quality":
        st.warning(
            "Hold the batch. One image is too small, has no brightness variation "
            "and lacks a parent record."
        )
    else:
        st.info("No crossing detected in this simulation. Independent review is still required.")
    st.caption(
        language.message(
            "Missing parent or session · {}   /   Visual links · {}",
            issues["missing_lineage"],
            issues["similarity_links"],
        )
    )
    return case, data, "Download practice check (JSON)"


BUILD = "Dataset V1"
PROFILES = {
    sources.CR7: "CR7 format · boxes",
    sources.SYNTH: "Synthetic Metal · image classes",
}
SCENARIOS = {
    "baseline": "Complete pairs",
    "annotations": "Missing and conflicting labels",
    "leakage": "One item in both sets",
}
ROLES = {"train": "Training", "validation": "Validation", "excluded": "Excluded"}
REASONS = {
    "crossing": "This parent appears in both sets. Both views are excluded.",
    "alias": "Unapproved spelling or code. Keep the published class unchanged.",
    "missing_label": "No matching annotation. Never interpret a missing label as clear.",
    "unknown_class": "Unknown class. Check the source dictionary.",
    "conflict": "A clear label and a defect refer to the same image.",
    "mixed": "Several classes need review. The original codes stay separate.",
    "bounds": "The box extends beyond the image. No coordinates were clipped.",
}
_CPU = PREFIX + "cpu_result"


def _preview(source, case, rows):
    choices = {
        row["id"]: language.Literal(f"{row['id']:02} · {language.label(ROLES[row['assignment']])}")
        for row in rows
    }
    number = st.selectbox(
        "Inspect a generated row",
        choices.keys(),
        format_func=choices.__getitem__,
        # Row numbers recur across builds. Remount the control so that a
        # previous role or category cannot remain visible for the same ID.
        key=f"{PREFIX}row_{source}_{case}",
    )
    row = rows[number - 1]
    # Keep longer translated category names in wrapping text on narrow screens.
    st.caption(
        language.message(
            "Review category · {}", language.label(dataset_labels_ui.CATEGORIES[row["category"]])
        )
    )
    image = training_examples.render(source, number)
    left, right = st.columns([1, 2])
    with left, st.container(width=image.width):
        st.image(
            image,
            width="stretch",
            output_format="PNG",
            alt=language.message("Generated comparison view {}", number),
        )
    with right:
        st.markdown(
            language.message(
                "**Row {}** · Parent {} · Session {}", number, row["parent"], row["session"]
            )
        )
        for issue in row["issues"]:
            st.warning(REASONS.get(issue, "Check the annotation and group before use."))
        for entry in row["annotations"]:
            st.write(
                language.message(
                    "Source label {} · {}",
                    entry["code"],
                    language.label(dataset_labels_ui.CATEGORIES[entry["family"]]),
                )
            )
            if "yolo" in entry:
                st.text(language.Literal("YOLO   " + entry["yolo"]))
                st.caption(language.message("Pixel edges · {}", " / ".join(entry["xyxy"])))
        if source == sources.SYNTH:
            st.caption("Image label only. No box or pixel mask is inferred.")
        elif not row["issues"]:
            st.caption("Pixel edges return to the original normalized box without rounding.")


def _build():
    st.caption("Generated examples only. Rebuild a development manifest without opening a dataset.")
    left, right = st.columns(2)
    source = left.selectbox(
        "Label format", PROFILES.keys(), format_func=PROFILES.__getitem__, key=PREFIX + "profile"
    )
    case = right.selectbox(
        "Pairing scenario",
        SCENARIOS.keys(),
        format_func=SCENARIOS.__getitem__,
        key=PREFIX + "scenario",
    )
    result = training_dataset.reproduce(source, case)
    data = result["manifest"]
    digest = result["manifest_sha256"]
    _counts((label, data["counts"][role]) for role, label in ROLES.items())
    if data["status"] == "HOLD":
        st.warning(
            language.message(
                "Batch on hold. Unmatched annotations · {}. Groups in both sets · {}. "
                "Inspect the excluded rows.",
                data["pairing"]["unmatched_annotations"],
                data["inventory_check"]["findings"]["crossing_groups"],
            )
        )
    else:
        st.info("Two identical builds. This exercise cannot approve data or start training.")
    _preview(source, case, data["rows"])
    with st.expander("Version and class mapping"):
        st.caption("Keep this manifest digest separately to compare a later rebuild.")
        st.text(language.Literal(digest))
        st.caption(
            language.Literal(data["mapping"]["release"] + " · v" + data["mapping"]["version"])
        )
        for code, entry in data["mapping"]["classes"].items():
            st.text(
                language.Literal(
                    f"{code} · {entry['name']} → "
                    f"{language.label(dataset_labels_ui.CATEGORIES[entry['family']])}"
                )
            )
    if st.session_state.get(_CPU, {}).get("manifest_sha256") != digest:
        st.session_state.pop(_CPU, None)
    if data["status"] != "HOLD":
        if st.button("Check CPU preprocessing", key=PREFIX + "run_cpu"):
            st.session_state[_CPU] = training_cpu.check(source, digest)
        if _CPU in st.session_state:
            cpu = result["cpu"] = st.session_state[_CPU]
            if cpu["status"] == "REPRODUCED":
                st.info(
                    "CPU · Two identical batches of eight generated images. "
                    "Tensor size 6 MiB. No model or GPU used."
                )
            else:
                st.warning(
                    "CPU check unavailable. Verify the pinned packages and generated inputs."
                )
    return "dataset-v1-" + source + "-" + case, result, "Download generated manifest (JSON)"


BENCH = "CPU comparison"
_RESULT = PREFIX + "benchmark_result"
STOPS = {
    "deadline": "The 60-second budget elapsed. Partial timings were discarded.",
    "mismatch": "The input bytes differed. Check the environment before repeating.",
    "unavailable": "CPU check unavailable. Verify the pinned packages and generated inputs.",
}


def _decimal(value, precision):
    text = f"{value:.{precision}f}"
    return text.replace(".", ",") if language.greek() else text


def _measurements(result):
    st.info("All input bytes matched. Times cover eight generated views per pass.")
    st.markdown("**Median preprocessing time**")
    _counts(
        (language.message("Batch of {}", r["batch"]), _decimal(r["median_ns"] / 1e6, 2) + " ms")
        for r in result["summary"]
    )
    for r in result["summary"]:
        st.caption(
            language.message(
                "Batch of {} · {}–{} ms per pass · {} MiB per tensor",
                r["batch"],
                _decimal(r["min_ns"] / 1e6, 2),
                _decimal(r["max_ns"] / 1e6, 2),
                _decimal(r["tensor_bytes"] / 2**20, 1),
            )
        )
    st.caption(
        "Tensor size excludes process memory. These timings cannot predict model speed "
        "or accuracy. Keep the report digest separately."
    )
    st.text(language.Literal(result["report_sha256"]))


def _benchmark():
    source = st.selectbox(
        "Label format",
        PROFILES.keys(),
        format_func=PROFILES.__getitem__,
        key=PREFIX + "bench_profile",
    )
    prepared = training_benchmark.plan(source)
    digest = prepared["recipe_sha256"]
    st.caption(
        "Compare batches of 2, 4 and 8 on the same eight generated training views. "
        "Validation views stay out. No model or GPU is used."
    )
    with st.expander("Timing protocol and recipe digest"):
        st.caption(
            "First check two full 6 MiB tensors against a NumPy reference. "
            "These checks are outside the timed samples."
        )
        st.write(
            "Warm up once per size, then rotate the order over six rounds. Each pass "
            "includes generation, pixel checks, conversion and hashing."
        )
        st.caption(
            "Stop between passes after 60 seconds or on a mismatch. Only complete runs "
            "show timings. Download the recipe before running to keep a separate copy."
        )
        st.text(language.Literal(digest))
    if st.session_state.get(_RESULT, {}).get("recipe_sha256") != digest:
        st.session_state.pop(_RESULT, None)
    if st.button("Compare CPU batches", key=PREFIX + "benchmark"):
        st.session_state.pop(_RESULT, None)
        st.session_state[_RESULT] = training_benchmark.run(source, digest)
    if _RESULT not in st.session_state:
        return "recipe-" + source, prepared, "Download CPU recipe (JSON)"
    result = st.session_state[_RESULT]
    if result["status"] == "MEASURED":
        _measurements(result)
    else:
        st.warning(STOPS[result["reason"]])
    return "comparison-" + source, result, "Download CPU report (JSON)"


def render(root):
    st.markdown("**5K.2 · AI Training Foundation**")
    st.caption("Development only. No dataset access, training or independent evaluation.")
    view = st.radio(
        "Training preparation", (PLAN, CHECK, BUILD, BENCH), horizontal=True, key=PREFIX + "view"
    )
    if view != BUILD:
        st.session_state.pop(_CPU, None)
    if view != BENCH:
        st.session_state.pop(_RESULT, None)
    try:
        name, data, label = {PLAN: _plan, CHECK: _practice, BUILD: _build, BENCH: _benchmark}[
            view
        ]()
    except (ValueError, OSError, ImportError, MemoryError):
        st.session_state.pop(_CPU, None)
        st.session_state.pop(_RESULT, None)
        st.warning("Preparation unavailable. Recheck the generated inputs before exporting.")
        return
    st.download_button(
        label,
        panel.evidence_download(root, json.dumps(data, indent=2).encode()),
        file_name=f"FactoryVision-training-{name}.json",
        key=PREFIX + "download_" + name,
        mime="application/json",
        on_click="ignore",
    )
