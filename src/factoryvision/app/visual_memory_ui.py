"""Deliberate local saves and case management. Never load a model or replay a review."""

import hashlib

from PIL import ImageDraw

from factoryvision.app import (
    blind_ui,
    case_library,
    follow_up_ui,
    reinspection_ui,
    retrieval_ui,
    root_cause_ui,
    trace_ui,
)
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import visual_case as case
from factoryvision.inference import visual_store as store

_LIMITS = "Crop · 30 days. Map and case · 90 days. A reference keeps the map and case for 180 days."
_GROUPS = (
    "Reuse a part number for repeat views. Reuse a setup number for the same camera "
    "position and lighting. Use anonymous numbers only."
)


def housekeeping(root):
    try:
        store.expire(root)
    except store.StorageError:
        st.warning(
            "Visual memory expiry could not be verified. Check local storage before using it."
        )


def _pictures(visual):
    info = visual.info
    thumb = visual.thumbnail()
    image = case.map_image(visual.grid, info.frame).convert("RGB")
    outline = [
        round(n * (side - 1) / 100) for n, side in zip(info.box, image.size * 2, strict=True)
    ]
    ImageDraw.Draw(image).rectangle(outline, outline=(0, 190, 170), width=2)
    left, right = st.columns(2)
    if thumb is not None:
        left.image(
            thumb, caption="Selected crop", alt="Reviewed product region", output_format="PNG"
        )
    else:
        left.info("The 30-day crop has expired.")
    right.image(
        image,
        caption="Relative map · selected region in teal",
        alt="Grayscale anomaly map with the selected region outlined",
        output_format="PNG",
    )
    x1, y1, x2, y2 = info.box
    st.caption(
        f"Region X {x1}–{x2}% · Y {y1}–{y2}% · Crop brightness {info.brightness:.2f} / 255. "
        "The map covers the frame. The outline is for display only."
    )
    if min(visual.grid) == max(visual.grid):
        st.caption("No visible intensity variation in this map.")


def _result(source, index, evidence, scope):
    if scope == "batch":
        return "Batch", next(row for row in source.rows if row.image_id == evidence.image_id)
    if st.session_state.get("active_page") == "Compare":
        return "Compare", source[index]
    return st.session_state.get("inspect_source", "Upload"), source[index]


def offer(root, scope, bundle, index, prefix):
    record = bundle.records[index]
    if record.decision.value == "NOT_REVIEWED":
        return
    e = record.evidence
    key = f"{prefix}visual-{index}-{len(record.history)}-"
    with st.expander("Defect Memory · Save a visual case"):
        st.caption(
            f"{e.image_id} · {e.model_id} · {record.decision.value} · "
            f"Revision {len(record.history)}"
        )
        st.caption(_LIMITS)
        st.caption(
            (
                "Windows profile protection is active. "
                if access.protected(root)
                else "Private local storage is unencrypted. "
            )
            + "This snapshot survives clearing the result. "
            "Later review edits will not change it. No full photo, filename or notes."
        )
        if not st.toggle("Prepare a visual case", key=key + "prepare"):
            return
        st.caption(_GROUPS)
        left, right = st.columns(2)
        part = left.number_input(
            "Part group", min_value=1, max_value=999999, value=None, step=1, key=key + "part"
        )
        setup = right.number_input(
            "Setup group", min_value=1, max_value=999999, value=None, step=1, key=key + "setup"
        )
        tag = st.selectbox(
            "Operator observation",
            case.tags(record.decision, e.research_flag),
            index=None,
            key=key + "tag",
            help="Choose explicitly. An observation is not a verified defect label.",
        )
        x = st.slider("Horizontal region (%)", 0, 100, (25, 75), key=key + "x")
        y = st.slider("Vertical region (%)", 0, 100, (25, 75), key=key + "y")
        if not part or not setup or not tag:
            st.caption("Enter both group numbers and select an observation to preview.")
            return
        if not (0 < x[1] - x[0] <= 75 and 0 < y[1] - y[0] <= 75):
            st.info("Choose a region between 1% and 75% on each axis.")
            return
        try:
            origin, result = _result(bundle.source, index, e, scope)
            visual = case.prepare(
                record,
                origin,
                result,
                box=(x[0], y[0], x[1], y[1]),
                tag=tag,
                part=part,
                setup=setup,
            )
        except (ValueError, TypeError, OSError, AttributeError, IndexError, StopIteration):
            st.warning("Preview unavailable for this result or region. No case saved.")
            return
        _pictures(visual)
        production = bundle.production.get(e.image_id)
        if production:
            trace_ui.describe(production)
            st.caption(
                "Saving retains these codes until this visual case expires or is deleted. "
                "The first traced save upgrades this store. Older apps cannot read it."
            )
        token = hashlib.sha256(
            visual.info.to_json().encode() + visual.grid + visual.crop + repr(production).encode()
        ).hexdigest()
        allowed = st.checkbox(
            "I may keep this case locally. It contains no sensitive or official test data.",
            key=key + "consent-" + token,
        )
        if st.button(
            "Save to Defect Memory",
            key=key + "save-" + token,
            disabled=not allowed,
            icon=":material/bookmark_add:",
        ):
            try:
                identity = store.save(root, visual, permitted=allowed, production=production)
            except (store.StorageError, case.InvalidCase) as exc:
                st.warning(str(exc))
            else:
                st.success(f"Saved case {identity[:12]}. Manage it in Reports → Visual memory.")


def _actions(root, inventory, entry, context):
    token = inventory.token
    key = "visual-action-" + token + entry.key + context
    name = "Renew reference" if entry.pinned is not None else "Pin as reference"
    st.caption("References expire 180 days after pinning or renewal. Crop expiry stays fixed.")
    agree = st.checkbox(
        "I may keep this map, review and follow-up for 180 days from now", key=key + "reference"
    )
    if st.button(name, key=key + "pin", disabled=not agree):
        store.pin(root, token, entry.key, confirmed=agree)
        st.session_state["fv_visual_message"] = "Reference saved. Crop expiry is unchanged."
        st.rerun()
    with st.expander("Remove visual cases", type="compact"):
        st.caption(
            "Permanently removes the case and follow-up history from this store. "
            "Current results, scalar history and downloads stay unchanged."
        )
        options = ["This case"]
        if not context and len(inventory.entries) > 1:
            options.append("All visual cases")
        all_cases = (
            st.radio("Delete from visual memory", options, key=key + "scope", horizontal=True)
            != "This case"
        )
        description = (
            f"all {len(inventory.entries)} visual cases" if all_cases else f"case {entry.key[:12]}"
        )
        confirmed = st.checkbox(
            f"I confirm permanent deletion of {description}", key=key + "confirm-" + description
        )
        if st.button(
            "Clear visual memory" if all_cases else "Delete case",
            key=key + "delete-" + description,
            disabled=not confirmed,
        ):
            store.remove(root, token, None if all_cases else entry.key, confirmed=confirmed)
            st.session_state["fv_visual_message"] = "Visual memory deletion complete."
            st.rerun()


def _manage(root):
    requested = st.session_state.pop("fv_follow_selection", None)
    expected = st.session_state.pop("fv_dashboard_visual", None)
    inventory = store.inventory(root)
    entries = inventory.entries
    if not root_cause_ui.jump_valid("Visual", entries):
        return
    if expected and not any(e.key == requested and e.version == expected for e in entries):
        st.warning("Visual work item changed. Return to the dashboard.")
        return
    if not entries:
        st.info(
            "No saved visual cases. Save a human review, then choose Save a visual case."
            if access.can("review")
            else "No saved visual cases."
        )
        if access.can("run"):
            st.caption(
                "Try Visual retrieval in Demo → Generate synthetic demo without saving cases."
            )
        return
    st.caption(
        f"{len(entries)} / {store.LIMIT} cases · "
        f"References {sum(e.pinned is not None for e in entries)} · "
        f"Crops {sum(e.has_crop for e in entries)} · Database {inventory.file_bytes / 1024:.1f} KiB"
    )
    visible, context = case_library.browse(entries, inventory.as_of)
    if not visible:
        return
    choices = {e.key: e for e in visible}

    today = store.today()

    def label(k):
        entry = choices[k]
        info = entry.info
        alert = case_library.expiry(entry, inventory.as_of)
        status = follow_up_ui.summary(entry.current, today) + " · " if entry.current else ""
        if entry.causes:
            status += "Cause " + entry.causes[-1].finding.status + " · "
        if entry.repair:
            status += "Reinspected · "
        if alert:
            status = f"{alert.kind} expires {alert.label} · " + status
        return (
            f"{k[:12]} · Part {info.part} · {status}{info.evidence.category} · "
            f"{info.tag} · {store.utc(entry.saved)}"
        )

    selection_key = "visual-case-" + inventory.token + context
    if requested and requested not in choices:
        st.warning("The requested visual case is unavailable. Check your selection.")
        return
    if requested in choices:
        st.session_state[selection_key] = requested
    identity = st.selectbox(
        "Visual case",
        list(choices),
        format_func=label,
        key=selection_key,
    )
    selected = choices[identity]
    info = selected.info
    evidence = info.evidence
    kind = "Reference" if selected.pinned is not None else "Standard case"
    st.markdown(f"**Case {identity[:12]}** · {kind}")
    if selected.current:
        st.markdown(f"**{follow_up_ui.summary(selected.current, today)}**")
    alert = case_library.expiry(selected, inventory.as_of)
    if alert:
        if alert.kind == "Crop":
            effect = "The map, review and follow-up stay until case expiry."
        elif case_library.pending(selected) or case_library.awaiting(selected):
            effect = "Unfinished work will be lost. Review it before expiry."
        else:
            effect = "The map, review and any follow-up will be removed."
        st.warning(f"{alert.kind} expires {alert.label} · {store.utc(alert.deadline)}. {effect}")
    trace_ui.saved(selected.production)
    st.caption(f"Saved observation · {info.tag}")
    st.caption(
        f"{evidence.model_id} · {info.source} · {evidence.image_id} · "
        f"Part {info.part} · Setup {info.setup}"
    )
    st.caption(
        f"Saved {store.utc(selected.saved)} · Map and case expire {store.utc(selected.expires)}"
    )
    if selected.has_crop:
        st.caption(f"Crop expires {store.utc(selected.photo_until)}")
    else:
        st.caption("Crop expired. The map and review remain available.")
    follow_up_ui.render(root, inventory, selected, context)
    if st.toggle("Show saved visuals", key="visual-show-" + inventory.token + identity + context):
        _pictures(store.load(root, inventory.token, identity))
    with st.expander("Visual case details", type="compact"):
        st.text(f"Case · {identity}")
        st.text(f"Inspection · {evidence.inspection_id}")
        st.text(f"Model SHA-256 · {evidence.artifact_sha256}")
        st.text(f"Local observation · {info.decision} · Revision {info.revision} · {info.reviewed}")
        st.text(
            f"Score {evidence.score} · Frozen threshold "
            f"{evidence.threshold if evidence.threshold is not None else 'unavailable'}"
        )
        st.caption(
            f"Frame {info.frame[0]} × {info.frame[1]} · "
            f"Original map {info.map_size[0]} × {info.map_size[1]} · "
            f"Map maximum {info.ceiling} · Stored image data {selected.bytes_used / 1024:.1f} KiB"
        )
        st.caption("Operator observations only. No verified labels.")
    blind_ui.manage(root, selected, inventory.token)
    root_cause_ui.case_panel(root, selected, inventory.token)
    reinspection_ui.render(root, selected, token=inventory.token)
    retrieval_ui.saved(root, inventory, selected, visible, context)
    if access.can("retain") and access.can("delete"):
        _actions(root, inventory, selected, context)


def reports(root):
    with st.container(border=True, key="fv-card-visual-memory", gap="small"):
        st.subheader("Visual memory")
        st.caption("Manage cases saved from Human review. " + _LIMITS)
        if not st.toggle("Open visual memory", key="fv_visual_open"):
            return
        message = st.session_state.pop("fv_visual_message", None)
        if message:
            st.success(message)
        st.button("Refresh visual memory", key="fv_visual_refresh")
        attempted = st.session_state.pop("fv_follow_attempt", False)
        if attempted:
            notice = st.empty()
        cause_notice = root_cause_ui.pending("Visual")
        repair_notice = reinspection_ui.pending("visual")
        try:
            _manage(root)
            root_cause_ui.stale(cause_notice)
            reinspection_ui.stale(repair_notice)
        except store.StorageError as exc:
            st.warning(str(exc))
        else:
            # Successful saves rerun. A stale button may disappear before its handler runs.
            if attempted:
                notice.warning(
                    "Follow-up was not saved. The view changed. Check the case and try again."
                )
