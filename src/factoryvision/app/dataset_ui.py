"""Explicit, session-only curation of new uploads for offline review."""

from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

from factoryvision.app import (
    aluminium_ui,
    dataset_allocation_ui,
    dataset_analytics_ui,
    dataset_balancing_ui,
    dataset_eligibility_ui,
    dataset_import_ui,
    dataset_labels_ui,
    dataset_leakage_ui,
    dataset_resolution_ui,
    dataset_sources_ui,
    dataset_versioning_ui,
    experiment_lab_ui,
    language,
    manual_ui,
    shift_ui,
    training_ui,
)
from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app.localized import st
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_manager as manager
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as manual
from factoryvision.inference import uploads

_PREFIX = panel.PREFIX
_STATE = _PREFIX + "draft"
_OPEN = _PREFIX + "open"
_ENTRY = _PREFIX + "entry"


def clear(*, keep_task=False):
    for key in list(st.session_state):
        if key.startswith(_PREFIX) and not (keep_task and key == panel.TASK):
            st.session_state.pop(key, None)


def _key(*values):
    return _PREFIX + sha256(repr(values).encode()).hexdigest()


def _code(label, key):
    return st.number_input(
        label, 1, 999999999, value=None, step=1, key=key, placeholder="Numeric code"
    )


def _reset(anchor, items=(), *, preserve_entry=False):
    st.session_state[_STATE] = (anchor, uuid4().hex, items)
    if not preserve_entry:
        st.session_state[_ENTRY] = uuid4().hex


def _prepare_image(prefix, payload):
    image = uploads.decode_upload(payload)
    ds._dimensions(*image.size)
    st.markdown("**Image and observation**")
    st.caption(
        "Use the labels in the original review record. Coordinates refer to the unrotated input."
    )
    left, right = st.columns(2)
    with right:
        obs = manual_ui._observation(prefix)
        region = None
        box = None
        if obs and obs.defect not in (manual.CLEAR, manual.UNCERTAIN):
            x = st.slider("Region X (%)", 0, 100, (25, 75), key=prefix + "x")
            y = st.slider("Region Y (%)", 0, 100, (25, 75), key=prefix + "y")
            box = (x[0], y[0], x[1], y[1])
            region = manual.coordinates(image.size, box)
            st.caption(f"Pixel bounds · {region}")
    with left:
        if box:
            shift_ui._outline(image, box)
        else:
            st.image(
                image,
                caption=f"Complete image · {image.width} × {image.height}",
                width="stretch",
                alt="New full image for the proposed record",
            )
    return obs, region


def _entry(items, anchor, epoch):
    upload = st.file_uploader(
        "New approved image",
        type=["png", "jpg", "jpeg"],
        key=_key(epoch, "upload"),
        help="One upright, opaque image at a time. 8 MiB and 2.5 MP maximum.",
    )
    if not upload:
        return
    payload = upload.getvalue()
    prefix = _key(epoch, sha256(payload).hexdigest())
    obs, region = _prepare_image(prefix, payload)
    st.markdown("**Origin and review**")
    st.caption(
        "Use station codes without names. Repeat the same physical item and capture group "
        "codes across every source and version."
    )
    first, second = st.columns(2)
    with first:
        source = _code("Source collection", prefix + "source")
        item = _code("Physical item", prefix + "item")
        capture = _code("Capture group", prefix + "capture")
        review = _code("Review record", prefix + "review")
    with second:
        method = st.selectbox("Documented reviews", ds.REVIEWS, index=None, key=prefix + "method")
        split = st.selectbox("Intended split", ds.SPLITS, index=None, key=prefix + "split")
        exposure = st.selectbox("Prior exposure", ds.EXPOSURE, index=None, key=prefix + "exposure")
    if all((obs, source, item, capture, review, method, split, exposure)):
        candidate = ds.candidate(
            payload,
            source=source,
            item=item,
            capture=capture,
            review=review,
            method=method,
            split=split,
            exposure=exposure,
            observation=obs,
            region=region,
        )
        if sum(len(c.image) for c in items) + len(candidate.image) > ds.MAX_TOTAL:
            st.warning("The new image would exceed the 32 MiB normalized limit.")
            return
        if st.button("Add to proposal", key=_key(prefix, candidate.record)):
            _reset(anchor, items + (candidate,))
            st.rerun()


def _review(items, prior, epoch, anchor):
    st.markdown("**Review this version**")
    st.caption(f"{len(items)} new · {len(prior)} previous · new images only in the ZIP")
    draft = tuple(c.record for c in items)
    records = prior + draft
    blocked, moved = panel.dashboard(prior, draft, epoch)
    if moved:
        updated = tuple(replace(c, record=row) for c, row in zip(items, moved, strict=True))
        _reset(anchor, updated, preserve_entry=True)
        st.rerun()
    st.table(
        [
            {"Row": i, "Item": r.item, "Group": r.capture, "Split": r.split, "Label": r.defect}
            for i, r in enumerate(records[len(prior) :], len(prior) + 1)
        ]
    )
    with st.expander("Check images and review records", key="fv-proposal-thumbs"):
        for i, c in enumerate(items, len(prior) + 1):
            r = c.record
            st.image(
                c.image,
                width="stretch",
                caption=f"Row {i} · {r.defect} · {r.severity}",
                alt=f"Proposed input {i}",
            )
            st.text(
                language.message(
                    "Source {} · Review {} · {} · {}",
                    r.source,
                    r.review,
                    language.label(r.method),
                    language.label(r.exposure),
                )
            )
            st.text(
                language.message("Pixel bounds · {}", r.region or language.label("Whole image"))
            )
    remove = st.selectbox(
        "Remove new row",
        range(len(prior) + 1, len(records) + 1),
        index=None,
        key=_key(epoch, "remove"),
    )
    if st.button("Remove selected row", disabled=remove is None, key=_key(epoch, "drop")):
        index = remove - len(prior) - 1
        _reset(anchor, items[:index] + items[index + 1 :], preserve_entry=True)
        st.rerun()
    return not blocked


def _builder(root):
    st.caption(
        "Start with new files only. Do not select historical test data. The proposal stays "
        "in this session until downloaded. Closing the builder, changing product or workspace, "
        "or withdrawing either permission clears all new rows."
    )
    extending = (
        st.radio(
            "Version history",
            ["Continue from manifest", "Start a new study"],
            horizontal=True,
            key=_PREFIX + "mode",
        )
        == "Continue from manifest"
    )
    study = _code("Study code", _PREFIX + "study")
    rights = _code("Rights record", _PREFIX + "rights")
    days = st.selectbox("Permitted retention (days)", ds.DAYS, index=None, key=_PREFIX + "days")
    prior = None
    if extending:
        file = st.file_uploader(
            "Latest approved manifest", type="json", key=_PREFIX + "manifest", max_upload_size=1
        )
        if file:
            prior = file.getvalue()
    anchor = _key(extending, study, rights, days, sha256(prior or b"").hexdigest())
    old = st.session_state.get(_STATE)
    if not old or old[0] != anchor:
        _reset(anchor)
    if not (study and rights and days and (prior or not extending)):
        st.info("Enter the codes and retention period. Changing these settings clears new rows.")
        return
    st.caption(
        "Changing version history, codes or retention clears new rows. Keep the latest "
        "manifest private. Both downloads include the full history with 8 × 8 RGB "
        "thumbnails, review codes and any station approver IDs."
    )
    st.caption(
        "Each source code must identify one release and its acquisition log. Keep generated "
        "examples and all historical tests outside this study."
    )
    allowed = st.checkbox(
        "I have separate rights to use these original, non-synthetic images and labels "
        "for the declared splits.",
        key=anchor + "rights",
    )
    retain = st.checkbox(
        "I have permission to retain new images and records for the selected period and "
        "prior records and thumbnails until the earliest deadline.",
        key=anchor + "retain",
    )
    if not allowed or not retain:
        _reset(anchor)
        return
    history = manager.history(prior, study)
    rows = history.rows
    if rows:
        st.info(
            "The supplied history is internally consistent. This builder has not checked "
            "the separate receipts. Use Review a version before starting the draft."
        )
    deadline = (ds._today() + timedelta(days=days)).isoformat()
    st.write(
        language.message(
            "Draft version {} · {} earlier records · earliest deadline {} UTC",
            len(history.versions) + 1,
            len(rows),
            min(history.deadline or deadline, deadline),
        )
    )
    if history.versions and history.versions[-1].rights != rights:
        st.warning(
            "The rights record changed between versions. Check each release with the custodian."
        )
    _, epoch, items = st.session_state[_STATE]
    if len(items) < ds.MAX_ITEMS and len(rows) + len(items) < ds.MAX_LEDGER:
        try:
            _entry(items, anchor, st.session_state[_ENTRY])
        except (ds.Rejected, uploads.InputRejected, manual.ManualError) as exc:
            st.warning(str(exc))
    else:
        st.info("Image limit reached for this version or study.")
    if not items:
        if rows:
            panel.dashboard(rows, (), epoch)
        return
    if not _review(items, rows, epoch, anchor):
        return
    if st.session_state.get(_key(st.session_state[_ENTRY], "upload")) is not None:
        st.info("Add or remove the pending upload before confirming this version.")
        return
    st.warning(
        "Private, unencrypted export. Keep the ZIP and manifest together under controlled "
        "access. Enforce deletion outside this app."
    )
    today = ds._today()
    if not st.checkbox(
        "I verified the records, complete version history and no historical test reuse. I "
        "approve these rows for offline review.",
        key=_key(epoch, "confirm", today),
    ):
        return
    proposal = ds.build(
        root,
        items,
        study=study,
        rights=rights,
        days=days,
        prior=prior,
        authorized=allowed,
        retain=retain,
        approved=True,
    )
    if ds._today() != today:
        st.rerun()
    name = f"proposal-{proposal.revision}-{proposal.version[:12]}"
    st.text(f"Version {proposal.revision} · {proposal.version}")
    st.write(f"Earliest deletion deadline · {proposal.deadline} UTC")
    st.caption(
        "Only new full-size images enter the ZIP. Both files include all thumbnails and "
        "records. Neither grants training or evaluation permission."
    )
    st.download_button(
        "Download proposal ZIP",
        ds.delivery(root, proposal),
        file_name=name + ".zip",
        mime="application/zip",
        key=_key(epoch, "zip"),
        on_click="ignore",
    )
    st.download_button(
        "Download cumulative manifest",
        ds.delivery(root, proposal, manifest=True),
        file_name=name + ".json",
        mime="application/json",
        key=_key(epoch, "json"),
        on_click="ignore",
    )


def _build_panel(root):
    st.subheader("Dataset builder")
    st.caption(
        "Prepare a private proposal for review. Saved inspections are never added automatically."
    )
    if not st.toggle("Open dataset builder", key=_OPEN):
        st.session_state.pop(_STATE, None)
        return
    st.button("Discard dataset draft", on_click=clear)
    _builder(root)


def _switch_source_view(destination, primary):
    clear()
    st.session_state[panel.TASK] = destination
    field = (
        dataset_sources_ui.PRIMARY
        if destination == panel.SOURCES
        else dataset_eligibility_ui.SOURCE
    )
    st.session_state[field] = primary


def reports(root):
    if not access.can("export"):
        clear()
        return
    with st.container(border=True, gap="small", key="fv-dataset-manager"):
        st.subheader("AI Dataset Manager")
        st.caption(
            "Proposals are for offline review only. No training or evaluation is authorized. "
            "Changing task clears the draft and practice progress."
        )
        names = {name: panel.task_name(name) for name in panel.TASKS}
        task = st.selectbox(
            "Dataset task",
            names.keys(),
            format_func=names.__getitem__,
            key=panel.TASK,
            on_change=clear,
            kwargs={"keep_task": True},
        )
        panel.task_context(task)
        try:
            if task == panel.PRACTISE:
                panel.rehearse()
            elif task == panel.REVIEW:
                panel.review_version(root)
            elif task == panel.ALUMINIUM:
                aluminium_ui.render(root)
            elif task == panel.TRAINING:
                training_ui.render(root)
            elif task == panel.LAB:
                experiment_lab_ui.render(root)
            elif task == panel.SOURCES:
                primary = dataset_sources_ui.render(root)
                st.button(
                    "Check primary source eligibility",
                    on_click=_switch_source_view,
                    args=(panel.ELIGIBILITY, primary),
                )
            elif task == panel.BULK:
                dataset_import_ui.render(root)
            elif task == panel.LABELS:
                dataset_labels_ui.render(root)
            elif task == panel.LEAKAGE:
                dataset_leakage_ui.render(root)
            elif task == panel.RESOLUTION:
                dataset_resolution_ui.render(root)
            elif task == panel.BALANCE:
                dataset_balancing_ui.render(root)
            elif task == panel.ALLOCATION:
                dataset_allocation_ui.render(root)
            elif task == panel.ANALYTICS:
                dataset_analytics_ui.render(root)
            elif task == panel.VERSIONING:
                dataset_versioning_ui.render(root)
            elif task == panel.ELIGIBILITY:
                primary = dataset_eligibility_ui.render(root)
                st.button(
                    "Review this source in the registry",
                    on_click=_switch_source_view,
                    args=(panel.SOURCES, primary),
                )
            else:
                _build_panel(root)
        except ds.Rejected as exc:
            st.warning(str(exc))
