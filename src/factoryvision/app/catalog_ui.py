"""Catalog presentation through existing artifact checks, without model inference."""

from importlib.resources import files
from pathlib import PurePosixPath

from factoryvision.app import model_management_ui as center
from factoryvision.app import presentation
from factoryvision.app.localized import st
from factoryvision.app.registry_ui import render_history, render_provenance
from factoryvision.inference.model_registry import RegistryInvalid, registry_records


def render(coordinator, category):
    try:
        records = registry_records(coordinator)
    except RegistryInvalid as exc:
        center.clear()
        st.error(str(exc))
        return
    entries = tuple(record.catalog for record in records)
    with st.container(key="fv-catalog-summary", gap="xxsmall"):
        st.markdown(
            f"**Both categories · {len(entries)} registered methods · "
            f"{sum(e.available for e in entries)} with verified local artifacts**"
        )
        st.caption(
            "Registration, local availability and research evaluation are separate facts. "
            "None of these methods is independently validated for industrial acceptance."
        )
    opened = st.toggle("Open Model Management Center", key=center.OPEN)
    if not opened:
        center.clear_work()
    slot = st.container() if opened else None
    layout = st.container(horizontal=True, key="fv-catalog-grid", gap="medium")
    for group, label in zip(
        ("cashew", "metalparts"),
        ("Cashew", "MetalParts"),
        strict=True,
    ):
        methods = tuple(e for e in entries if e.definition.identity.category == group)
        all_unavailable = not any(e.available for e in methods)
        with layout.container(border=True, key="fv-card-catalog-" + group, gap="small"):
            st.subheader(label)
            st.caption(f"{len(methods)} registered methods")
            if all_unavailable:
                st.markdown("**All unavailable locally** · Model cards available")
            for index, entry in enumerate(methods):
                definition, info = entry.definition, entry.definition.identity
                if index:
                    st.divider()
                st.markdown("**" + info.name + "**")
                if not all_unavailable:
                    st.caption("Verified files" if entry.available else "Unavailable")
                st.caption(definition.learning + ". " + definition.evaluation)
                card_name = PurePosixPath(definition.documentation).name
                st.download_button(
                    "Download model card",
                    files("factoryvision.app").joinpath("model_cards", card_name).read_bytes(),
                    file_name=card_name,
                    mime="text/markdown",
                    key="model-card-" + info.model_id,
                    on_click="ignore",
                )
    st.caption("File verification only. Models load on explicit inference; nothing is downloaded.")
    with st.expander("Registry summary"):
        presentation.table(
            [
                {
                    "Model": e.definition.identity.name,
                    "Category": e.definition.identity.category,
                    "Family": e.definition.family,
                    "Local artifacts": "Verified files" if e.available else "Unavailable",
                }
                for e in entries
            ],
            "catalog",
        )
    st.subheader("Method details & provenance")
    st.caption(
        "Category: "
        + ("Cashew" if category == "cashew" else "MetalParts (experimental)")
        + " · Change category in navigation. Catalog selection does not change inspection models."
    )
    choices = {
        e.definition.identity.model_id: e
        for e in entries
        if e.definition.identity.category == category
    }
    selected = (slot if opened else st).selectbox(
        "Catalog method",
        list(choices),
        format_func=lambda key: choices[key].definition.identity.name,
        key="catalog_model_" + category,
    )
    entry = choices[selected]
    record = next(r for r in records if r.catalog == entry)
    if opened:
        with slot:
            center.render(coordinator.cashew.root, records, record)
    definition, info = entry.definition, entry.definition.identity
    st.subheader(info.name)
    st.caption("Stable model ID: " + info.model_id + " · Category: " + info.category)
    st.write(definition.family + " · " + definition.learning)
    st.caption("Local runtime: Python 3.14.10 · PyTorch CPU · Pillow")
    st.warning(definition.evaluation)
    if entry.available:
        st.success(
            "Registered artifact files verified. Runtime loading is checked again on "
            "explicit inference; file verification alone is not a prediction."
        )
    else:
        st.error("Registered artifacts unavailable or incompatible. Real inference is disabled.")
        presentation.setup_help()
    st.write("Preprocessing: " + definition.preprocessing)
    st.write("Outputs: " + ", ".join(definition.outputs))
    st.write("Score: " + info.score_label)
    st.write(
        "No validated binary threshold."
        if info.frozen_threshold is None
        else f"Frozen research threshold: {info.frozen_threshold:.17g}; score > threshold."
    )
    with st.expander("Artifact identity and pretrained components"):
        st.caption("Expected artifact SHA-256")
        st.code(info.registered_artifact_sha256, language=None)
        st.caption("Verified local artifact SHA-256")
        st.code(entry.verified_artifact_sha256 or "Unavailable", language=None)
        if definition.pretrained_sha256:
            st.write("Frozen torchvision ResNet18 IMAGENET1K_V1 component; not newly trained here.")
            st.code(definition.pretrained_sha256, language=None)
            st.link_button("Pretrained component source (external)", definition.pretrained_url)
        else:
            st.write("No pretrained third-party component.")
        st.write("Model card in the source distribution: " + definition.documentation)
    with st.expander("Scientific limitations", expanded=False):
        for limitation in definition.limitations:
            st.write(limitation)
    render_provenance(record)
    render_history()
