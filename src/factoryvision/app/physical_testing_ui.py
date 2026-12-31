"""An explicitly opened, session-only worksheet inside Overview."""

from html import escape
from uuid import uuid4

from factoryvision import physical_testing as pt
from factoryvision.app import language, presentation
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import metal_surface

OPEN = "fv_pt_open"
STATE = "fv_pt_trial"
REV = "fv_pt_revision"


def _toggle():
    if not presentation.navigation_locked():
        st.session_state[OPEN] = not st.session_state.get(OPEN, False)


def toggle(role):
    if role not in pt.ROLES:
        return
    back = st.session_state.get(OPEN)
    st.button(
        "Back to dashboard" if back else "Physical Testing Wizard",
        key="fv_pt_toggle",
        icon=":material/arrow_back:" if back else ":material/checklist:",
        disabled=presentation.navigation_locked(),
        on_click=_toggle,
    )


def _save(trial):
    st.session_state[STATE] = trial
    st.session_state[REV] = uuid4().hex
    st.session_state["fv_pt_focus"] = True
    st.session_state.pop("fv_pt_values", None)
    st.rerun()


def _inspect():
    if not presentation.navigation_locked():
        st.session_state["manual_group"] = "MetalParts"
        st.session_state["manual_mode"] = True
        st.session_state["fv_plate_mode"] = metal_surface.PROFILE
        presentation.navigate("Image inspection")


def _outline(trial):
    done = trial.step if trial else 0
    lines = []
    for n, stage in enumerate(pt.STAGES):
        current = ' aria-current="step"' if n == done and trial and trial.active else ""
        kind = "done" if n < done else "pending"
        text = escape(language.label(stage.title))
        lines.append(f'<li class="{kind}"{current}><span>{n + 1}</span>{text}</li>')
    st.html(language.Literal('<ol class="fv-pt-steps">' + "".join(lines) + "</ol>"))


def _start(role):
    st.subheader("Prepare a bench trial")
    st.write(
        "Follow the seven checks for one flat matte aluminium face. The wizard records your "
        "declarations. It cannot certify a station or release a part."
    )
    st.caption(
        "Have the first-use sheet, a known length, a golden reference and independent logs "
        "for two lots ready. Keep names and part IDs outside the wizard."
    )
    if st.button("Start rehearsal", type="primary", key="fv_pt_rehearse"):
        _save(pt.Trial())
    if role in pt.ATTENDED:
        st.divider()
        allowed = st.checkbox(
            "I am present at an approved bench and have permission to record this trial.",
            key="fv_pt_permission",
        )
        if st.button("Start attended worksheet", disabled=not allowed) and allowed:
            _save(pt.Trial(attended=True))
    else:
        st.info(
            "Owner mode supports rehearsal only. Attended work needs an operator or "
            "supervisor signed in at a protected station."
        )


def _records(trial):
    data = trial.data()
    with st.expander("Recorded steps and interruptions"):
        if not data:
            st.caption("No step has been recorded.")
        for stage in pt.STAGES[: trial.step]:
            st.markdown("**" + language.label(stage.title) + "**")
            for check in stage.checks:
                st.caption(language.message("✓ {}", language.label(check)))
            for field in stage.fields:
                st.write(
                    language.message(
                        "{} · {}", language.label(field.label), data[stage.key][field.name]
                    )
                )
        for n, stage_index in enumerate(trial.pauses, 1):
            st.write(
                language.message(
                    "Pause {} · Before {}", n, language.label(pt.STAGES[stage_index].title)
                )
            )
        if trial.stopped:
            st.write(trial.stopped)


def _summary(trial):
    results = trial.summary()
    if not results:
        return
    with st.container(border=True, gap="small"):
        st.markdown("**Recorded results**")
        if "max_abs_error_um" in results:
            st.write(
                language.message(
                    "Signed errors (μm) · {} / {} / {}",
                    *results["signed_errors_um"],
                )
            )
            st.caption(
                language.message(
                    "Largest absolute error {} μm · Range {} μm",
                    results["max_abs_error_um"],
                    results["range_um"],
                )
            )
        if "parts" in results:
            st.write(
                language.message(
                    "Distinct parts {} · Suspected {} · Unassessable {} · No visible scratch {}",
                    results["parts"],
                    results["suspected"],
                    results["unassessable"],
                    results["clear"],
                )
            )
            st.caption(
                language.message(
                    "Retakes {} · Handling {} s · Waiting {} s",
                    results["retakes"],
                    results["handling_s"],
                    results["waiting_s"],
                )
            )
            for number in results["over_budget_lots"]:
                st.warning(
                    language.message(
                        "Lot {} exceeds the mean handling budget. Review with operations.", number
                    )
                )
        if "agreeing" in results:
            review = trial.data()["review"]
            st.write(
                language.message(
                    "Agreement {} of {} · Open parts {} · Exceptions {}",
                    results["agreeing"],
                    review["paired"],
                    review["open"],
                    review["exceptions"],
                )
            )
            st.caption(
                language.message(
                    "Missed patterns {} · Unnecessary warnings {}",
                    review["missed"],
                    review["unnecessary"],
                )
            )
            if any(review[k] for k in ("open", "missed", "disagreed", "unnecessary", "exceptions")):
                st.warning(
                    "Escalate unresolved observations, warning errors and exceptions with "
                    "the supporting records."
                )


def _step(trial, prefix):
    if trial.needs_scale_review:
        st.subheader("Before the first lot")
        st.write(
            "Rounded values can hide a failure. Compare the original precision and uncertainty "
            "with both limits. Stop if any series fails or evidence is missing."
        )
        checked = st.checkbox(
            "I checked unrounded measurements and the log for other positions, operators "
            "and recaptures. All required series meet the agreed limits.",
            key=prefix + "scale",
        )
        if (
            st.button("Continue to first lot", disabled=not checked, key=prefix + "continue")
            and checked
        ):
            _save(trial.confirm_scale(True))
        return
    stage = pt.STAGES[trial.step]
    st.subheader(stage.title)
    st.write(stage.instruction)
    if stage.key in ("bench", "scale", "lot_a", "lot_b"):
        if trial.attended:
            st.button(
                "Open manual MetalParts inspection",
                key=prefix + "inspect",
                on_click=_inspect,
                disabled=presentation.navigation_locked(),
            )
        else:
            st.caption("Use generated examples only. Rehearsal does not require opening Inspect.")
    if stage.key == "scale":
        plan = trial.data()["plan"]
        st.caption(
            language.message(
                "Agreed limits · Absolute error {} μm · Range {} μm. Exceeding either stops "
                "the trial.",
                plan["max_error_um"],
                plan["max_range_um"],
            )
        )
    if stage.key == "lot_b":
        st.caption(language.message("First lot number · {}", trial.data()["lot_a"]["lot_code"]))
    if stage.fields:
        if not trial.attended and st.button("Fill example numbers", key=prefix + "example"):
            for field in stage.fields:
                st.session_state[prefix + field.name] = field.example
        values = []
        for i, field in enumerate(stage.fields):
            if i % 2 == 0:
                columns = st.columns(2, vertical_alignment="bottom")
            values.append(
                columns[i % 2].number_input(
                    field.label,
                    min_value=field.minimum,
                    max_value=9999999,
                    value=None,
                    step=1,
                    key=prefix + field.name,
                )
            )
    else:
        values = []
    # A click can race a number input's blur. Give confirmations and submission
    # fresh widget identities together, even when a value changes back.
    binding = (prefix, tuple(values))
    if st.session_state.get("fv_pt_values", (None,))[0] != binding:
        st.session_state["fv_pt_values"] = (binding, uuid4().hex)
    revision = prefix + st.session_state["fv_pt_values"][1] + "_"
    if values:
        st.caption("Changing a number clears these confirmations.")
    checks = [st.checkbox(label, key=revision + str(i)) for i, label in enumerate(stage.checks)]
    if st.button("Record step", type="primary", key=revision + "record"):
        try:
            updated = trial.advance(trial.step, values, checks)
        except ValueError as error:
            st.error(str(error))
        else:
            _save(updated)


def _interrupt(trial, prefix):
    with st.container(border=True, gap="small"):
        st.markdown("**Interrupt trial**")
        st.caption(
            "Pausing or stopping discards unrecorded fields. A stop is final for this worksheet."
        )
        if not trial.paused and st.button("Pause trial", key=prefix + "pause"):
            _save(trial.pause())
        reason = st.selectbox("Stop reason", pt.REASONS, index=None, key=prefix + "reason")
        if (
            st.button("Stop and use manual procedure", key=prefix + "stop", disabled=reason is None)
            and reason
        ):
            _save(trial.stop(reason))


def _handover(trial, role, prefix):
    if role in ("owner", "supervisor") and access.can("export"):
        name = "attended" if trial.attended else "rehearsal"
        st.download_button(
            "Download worksheet JSON",
            access.download(trial.encode(role)),
            file_name=f"metal-v1-{name}-worksheet.json",
            mime="application/json",
            key=prefix + "download",
            on_click="ignore",
        )
        st.caption(
            "Private snapshot of recorded steps only. Keep it with the site log. This file "
            "cannot resume a session."
        )
    else:
        st.caption(
            "Only a supervisor can export at a protected station. Use the approved site log "
            "before handover."
        )
    with st.expander("Discard worksheet"):
        discard = st.checkbox(
            "Discard all recorded steps and interruptions from this session.",
            key=prefix + "discard",
        )
        if (
            st.button("Discard and restart", key=prefix + "restart", disabled=not discard)
            and discard
        ):
            st.session_state.pop(STATE, None)
            st.session_state.pop(REV, None)
            st.session_state.pop("fv_pt_values", None)
            st.session_state["fv_pt_focus"] = True
            st.rerun()


def render(role):
    trial = st.session_state.get(STATE)
    if role not in pt.ROLES or (trial and trial.attended and role not in pt.ATTENDED):
        return
    work, rail = st.columns([2, 1], gap="large")
    with work, st.container(key="fv-pt-work", gap="small"):
        if trial is None:
            _start(role)
        else:
            prefix = "fv_pt_input_" + st.session_state[REV] + "_"
            mode = "Attended worksheet" if trial.attended else "Synthetic rehearsal"
            st.progress(
                trial.step / len(pt.STAGES),
                text=language.message(
                    "{} · {} of {} steps recorded",
                    language.label(mode),
                    trial.step,
                    len(pt.STAGES),
                ),
            )
            if trial.stopped:
                st.error(language.message("Stopped · {}", language.label(trial.stopped)))
                st.write(
                    "Preserve the record, notify quality and use the approved manual "
                    "procedure. Start a new worksheet only after clearance."
                )
                if trial.fallback:
                    st.caption("Manual fallback acknowledged.")
                elif st.button("Confirm manual fallback in use", key=prefix + "fallback"):
                    _save(trial.acknowledge())
            elif trial.paused:
                st.warning("Trial paused. Recheck the bench and permissions before continuing.")
                same = st.checkbox(
                    "Permissions, setup, samples and records are unchanged.", key=prefix + "same"
                )
                if st.button("Resume trial", disabled=not same, key=prefix + "resume") and same:
                    _save(trial.resume(same))
            elif trial.active:
                _step(trial, prefix)
            else:
                st.subheader(
                    "Awaiting site quality review" if trial.attended else "Rehearsal complete"
                )
                st.info(
                    "The worksheet is unsigned. Physical acceptance remains open. Record "
                    "the decision separately with site quality."
                )
            _summary(trial)
            _records(trial)
    with rail, st.container(key="fv-pt-rail", gap="small"):
        _outline(trial)
        st.caption(
            "Recorded steps stay in this session when you visit Inspect or Reports. Return "
            "through Overview. Unrecorded fields, images and references do not travel with "
            "you."
        )
        st.caption(
            "Refresh, sign-out or session expiry clears the worksheet. Keep the independent "
            "log up to date."
        )
        if trial is not None:
            if trial.active or trial.paused:
                _interrupt(trial, prefix)
            _handover(trial, role, prefix)
