"""A new view of a retained region, with a human fixed-frame alignment check."""

from hashlib import sha256

from PIL import Image, ImageStat

from factoryvision.app import language, trace_ui
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store, reinspection, traceability, uploads, visual_store


def _token(*values):
    return sha256(repr(values).encode()).hexdigest()


def _views(before, after):
    st.markdown("**Check alignment**")
    st.caption("Check fixed features outside the repair. Retake if the overlay shows double edges.")
    columns = st.columns(3)
    for column, label, crop in zip(
        columns,
        ("Before", "After", "50% overlay"),
        (before, after, Image.blend(before, after, 0.5)),
        strict=True,
    ):
        with column:
            st.image(
                crop,
                caption=label,
                alt=label + " · original inspection region",
                output_format="PNG",
                width="stretch",
            )
            if label != "50% overlay":
                st.caption(f"Brightness {ImageStat.Stat(crop.convert('L')).mean[0]:.2f} / 255")


def _reset(prefix):
    st.session_state[prefix] = st.session_state.get(prefix, 0) + 1


def _attempt(kind):
    st.session_state["repair_attempt_" + kind] = True


def pending(kind):
    if st.session_state.pop("repair_attempt_" + kind, False):
        return st.empty()
    return None


def stale(notice):
    if notice is not None:
        notice.warning("Reinspection was not saved. Check the current case and try again.")


def _capture(root, entry, reference, before, store, version, prefix):
    st.caption("Enter the codes from the repaired part. Use the same view, line and station.")
    generation = st.session_state.get(prefix, 0)
    key = prefix + str(generation)
    kind = "manual" if store is manual_store else "visual"
    method = st.selectbox("Post-repair entry method", traceability.METHODS, key=key + "method")
    links = trace_ui.inputs(
        (traceability.SINGLE,),
        method,
        key + method + "_",
        batch=False,
        context=" · After (" + kind + ")",
    )
    if not links:
        return
    after_id = links[traceability.SINGLE]
    reinspection.check_match(entry.production, after_id)
    trace_ui.describe(after_id)
    key += _token(after_id)
    action = st.selectbox("Corrective action", reinspection.ACTIONS, index=None, key=key + "action")
    if not action:
        return
    key += _token(action)
    same = st.checkbox(
        "I checked the physical part and completed repair against this case.", key=key + "same"
    )
    if not same:
        return
    st.caption("Changing the case, codes, action or workspace clears this draft.")
    st.caption("New JPEG or PNG only. Exclude people, personal details and official test data.")
    upload = st.file_uploader(
        "Post-repair image · " + kind,
        type=["png", "jpg", "jpeg"],
        max_upload_size=8,
        key=key + "upload",
    )
    if upload is None:
        return
    st.button("Clear reinspection · " + kind, on_click=_reset, args=(prefix,), key=key + "clear")
    payload = upload.getvalue()
    key += sha256(payload).hexdigest()
    permitted = st.checkbox("I have permission to inspect this new image.", key=key + "allowed")
    if not permitted:
        return
    after = reinspection.project(reference, before, payload)
    _views(before, after)
    comparable = st.checkbox(
        "Camera position, scale, lighting and focus are comparable.", key=key + "setup"
    )
    aligned = st.checkbox(
        "I checked the overlay. Fixed landmarks line up in both views.", key=key + "aligned"
    )
    if not (comparable and aligned):
        st.caption("Confirm both checks to assess the change. If unsure, retake the image.")
        return
    conclusion = st.selectbox(
        "Human conclusion", reinspection.CONCLUSIONS, index=None, key=key + "outcome"
    )
    if not conclusion:
        return
    key += _token(conclusion)
    st.caption(
        "One record per case. Both crops expire together. Repair details follow the case. "
        "The first save upgrades this store. Older apps cannot read it."
    )
    if not access.actor():
        st.caption("Owner workspace · Unencrypted local storage.")
    consent = st.checkbox(
        "I confirm this conclusion and may retain the new crop and repair details.",
        key=key + "consent",
    )
    if st.button(
        "Save reinspection · " + kind,
        key=key + "save",
        type="primary",
        disabled=not consent,
        on_click=_attempt,
        args=(kind,),
    ):
        decision = reinspection.Decision(
            after_id, action, conclusion, same, comparable, aligned, permitted, consent
        )
        store.reinspect(root, entry.key, version, payload, decision)
        jump = "manual_jump" if store is manual_store else "fv_follow_selection"
        st.session_state[jump] = entry.key
        st.session_state["repair_receipt"] = entry.key
        st.rerun()


def _receipt():
    # Keep keyboard focus beside the result when the tall draft disappears.
    with st.container(key="fv-repair-receipt"):
        st.success("Reinspection recorded. Post-repair upload cleared.")
        st.html(
            """<script>
            requestAnimationFrame(() => requestAnimationFrame(() => {
                const receipt = document.querySelector('.st-key-fv-repair-receipt');
                if (receipt) {
                    receipt.setAttribute('tabindex','-1');
                    receipt.focus({preventScroll:true});
                    receipt.scrollIntoView({block:'center', behavior:'instant'});
                }
            }));
            </script>""",
            unsafe_allow_javascript=True,
        )


def render(root, entry, *, image=None, token=None):
    if not entry.production:
        st.caption("Before and after requires a case saved with product traceability.")
        return
    manual = token is None
    store = manual_store if manual else visual_store
    reference = entry if manual else entry.info
    version = entry.version if manual else token
    record = entry.repair
    prefix = "repair_" + _token(entry.key, version)
    kind = "Manual" if manual else "Visual"
    st.markdown("**Before and after repair**")
    if record:
        if st.session_state.get("repair_receipt") == entry.key:
            st.session_state.pop("repair_receipt")
            _receipt()
        st.write(f"{record.action} · {record.conclusion}")
        st.caption(
            language.message(
                "Human conclusion · {} · {}",
                record.author or language.label("Local owner"),
                visual_store.utc(record.saved),
            )
        )
        st.caption(
            language.message(
                "After · Shift {} · {} · Capture and alignment confirmed by reviewer.",
                record.production.shift,
                language.label(record.production.method),
            )
        )
    if not entry.has_crop:
        st.caption("The original crop window has closed. No comparison is available.")
        return
    if not record and not access.can("reinspect"):
        st.caption("No reinspection recorded.")
        return
    label = "Show before and after" if record else "Reinspect after repair"
    if not st.toggle(label + " · " + kind, key=prefix + "open"):
        return
    with st.container(border=True, gap="small"):
        st.markdown(f"**{kind} case · {entry.key[:12]}**")
        left, top, right, bottom = reference.box
        w, h = reference.frame
        st.caption(
            f"Original frame {w} × {h} · Horizontal {left}–{right}% · Vertical {top}–{bottom}%"
        )
        st.caption(
            f"Crop deadline {visual_store.utc(entry.saved + visual_store.PHOTO)} · "
            "Human review only. No model or release decision."
        )
        if reference.source == "Batch":
            st.caption("Both regions use the same reduced Batch preview.")
        before = image if manual else visual_store.load(root, token, entry.key).thumbnail()
        if record:
            _views(before, store.load_after(root, entry.key, version))
            return
        try:
            _capture(root, entry, reference, before, store, version, prefix)
        except (
            reinspection.ReinspectionError,
            uploads.InputRejected,
            traceability.InvalidTrace,
        ) as exc:
            st.warning(str(exc))
