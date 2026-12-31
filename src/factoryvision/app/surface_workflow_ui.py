"""Station instructions and case decisions live in the existing manual queue."""

from hashlib import sha256

from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as store
from factoryvision.inference import surface_measurement
from factoryvision.inference import surface_workflow as flow
from factoryvision.inference.visual_store import utc


def _token(value):
    return sha256(repr(value).encode()).hexdigest()


def _attempt():
    st.session_state["manual_quality_attempt"] = True


def _saved(message):
    st.session_state.pop("manual_quality_attempt", None)
    st.session_state["manual_notice"] = message
    st.rerun()


def queue(cases, jump):
    if not any(c.rules for c in cases):
        return cases
    if jump:
        st.session_state["manual_quality_open"] = False
    pending = [
        c
        for c in cases
        if c.rules
        and c.has_crop
        and (not (latest := flow.current(c)) or latest.decision.action not in flow.FINAL)
    ]
    if not st.checkbox(
        language.message("Open quality reviews only ({})", len(pending)), key="manual_quality_open"
    ):
        return cases
    if not pending:
        st.info("No open quality reviews in this selection.")
    return pending


def _rule(rule):
    limits = rule.limits
    value = language.label("No length limit")
    if limits.length_um is not None:
        value = language.label(f"{limits.length_um / 1000:.3f}") + " mm"
    st.text(
        language.message(
            "Rule {} · {} · {} · {}", rule.number, limits.instruction, rule.actor, utc(rule.stamp)
        )
    )
    st.caption(
        language.message(
            "Up to {} marks · Maximum severity {} · {}",
            limits.marks,
            language.label(limits.grade),
            value,
        )
    )


def _checks(flags):
    hard = [language.label(f) for f in flags if f not in flow.NUMERIC]
    soft = [language.label(f) for f in flags if f in flow.NUMERIC]
    if hard:
        st.warning(language.message("Approval blocked · {}", " / ".join(hard)))
    if soft:
        st.warning(language.message("Numeric limits exceeded · {}", " / ".join(soft)))
    if not flags:
        st.info("No rule conflicts found. Human review is still required.")


def _configure(root, case, key, owner):
    if len(case.rules) >= flow.MAX_RULES:
        st.warning("Rule history full. Use the site quality procedure.")
        return
    if owner:
        st.info(
            "Preview only. Sign in as a station supervisor to activate rules or record a decision."
        )
    else:
        st.warning(
            "A new rule replaces the instruction for all matte plate cases at this station. "
            "Existing decisions will need review. Case history is preserved."
        )
    code = (
        "PREVIEW"
        if owner
        else st.text_input("New instruction and revision code", max_chars=24, key=key + "code")
    )
    if not owner:
        st.caption(
            "Use 3 to 24 uppercase letters, digits or hyphens, starting with "
            "a letter. No personal data."
        )
        if code and (not flow.code(code) or any(r.limits.instruction == code for r in case.rules)):
            st.warning("Enter a valid, unused instruction code.")
            return
    marks = st.selectbox("Maximum number of marks", range(6), index=None, key=key + "count")
    grade = st.selectbox("Maximum provisional severity", flow.GRADES, index=None, key=key + "grade")
    length = st.selectbox(
        "Physical length check",
        ("Limit each trace in mm", "No length limit"),
        index=None,
        key=key + "method",
    )
    um = None
    if length == "Limit each trace in mm":
        raw = st.text_input("Maximum length per trace (mm)", max_chars=11, key=key + "length")
        try:
            um = surface_measurement.micrometres(raw)
        except ValueError:
            st.caption("Enter a positive length with up to three decimals. Use a point or comma.")
            return
    if marks is None or not grade or not length or not code:
        return
    limits = flow.Limits(code, marks, grade, um)
    st.markdown("**Preview for this case**")
    _checks(flow.evaluate(case, limits))
    if owner:
        return
    key += _token(limits)
    confirmed = st.checkbox(
        "I have site authority and verified this instruction for the entire station profile.",
        key=key + "rule_ok",
    )
    if st.button("Activate new rule", key=key + "apply", disabled=not confirmed, on_click=_attempt):
        store.publish_rules(root, case.key, case.version, limits, confirmed=confirmed)
        _saved("Station quality rule activated. Review earlier decisions.")


def _decide(root, case, key):
    actor = access.actor()
    if actor == case.author:
        st.info("A different supervisor must decide on this inspection.")
        return
    choices = flow.options(case, actor)
    if not choices:
        st.warning("Decision history full. Use the site quality procedure.")
        return
    if flow.REOPEN in choices:
        st.caption(
            "Reopen the review to change a completed decision. Earlier entries remain visible."
        )
    else:
        st.caption(
            "Only a different supervisor from the author, reviewer and rule issuer can "
            "approve a documented numeric exception. Evidence checks cannot be waived."
        )
    action = st.selectbox("Quality action", choices, index=None, key=key + "action")
    if not action:
        return
    key += _token(action)
    reason = st.selectbox("Decision basis", flow.REASONS[action], index=None, key=key + "reason")
    if not reason:
        return
    code = None
    if action == flow.EXCEPTION:
        code = st.text_input("Concession reference", max_chars=24, key=key + "exception")
        if not flow.code(code):
            st.caption(
                "Use 3 to 24 uppercase letters, digits or hyphens, starting with "
                "a letter. No personal data."
            )
            return
    decision = flow.Decision(action, reason, code)
    if (previous := flow.current(case)) and decision == previous.decision:
        st.info("This action is already current.")
        return
    key += _token(decision)
    extra = False
    if code:
        extra = st.checkbox(
            "I verified the written concession for this part and all exceeded limits.",
            key=key + "waive",
        )
    ok = st.checkbox(
        "I have site authority and checked the case, applicable "
        "instruction and evidence for this action.",
        key=key + "confirm",
    )
    if st.button(
        "Record quality action",
        key=key + "save",
        disabled=not ok or bool(code and not extra),
        on_click=_attempt,
    ):
        store.decide(
            root, case.key, case.version, decision, confirmed=ok, exception_confirmed=extra
        )
        _saved("Quality action recorded.")


def _history(case):
    with st.expander("Quality history", type="compact"):
        st.caption("Newest first. Replaced entries are kept until case expiry or deletion.")
        for i, step in reversed(list(enumerate(case.steps, 1))):
            st.text(
                language.message(
                    "Entry {} · Rule {} · {} · {}", i, step.number, step.actor, utc(step.stamp)
                )
            )
            st.text(
                language.message(
                    "{} · {}",
                    language.label(step.decision.action),
                    language.label(step.decision.reason),
                )
            )
            if step.decision.exception:
                st.text(language.message("Concession · {}", step.decision.exception))
            if step.checks:
                st.caption(
                    language.message(
                        "Recorded checks · {}", " / ".join(language.label(f) for f in step.checks)
                    )
                )
        st.markdown("**Station rule history**")
        for rule in reversed(case.rules):
            _rule(rule)


def render(root, case):
    key = "manual_quality_" + case.version
    with st.container(border=True, gap="small"):
        st.markdown("**Inspection workflow**")
        latest = flow.current(case)
        if latest:
            st.text(language.message("Current action · {}", language.label(latest.decision.action)))
        elif case.steps:
            st.warning(
                "Earlier actions are historical. The case, instruction or evidence window changed."
            )
        elif not case.rules:
            st.caption("No station rule is active.")
        else:
            st.caption("No quality action recorded.")
        if not st.toggle("Open quality workflow", key="manual_quality_panel_" + case.key):
            return
        st.caption(
            "A station action applies to the inspected area only. "
            "It cannot release a product or certify a lot."
        )
        if case.rules:
            _rule(case.rules[-1])
            _history(case)
        if not case.has_crop:
            st.caption("The evidence window has closed. New quality actions are unavailable.")
            return
        if case.rules:
            _checks(flow.evaluate(case, case.rules[-1].limits))
        if not access.actor():
            _configure(root, case, key, True)
            return
        if not access.can("quality_decision"):
            st.caption("Only a supervisor can record quality actions.")
            return
        if case.rules and not st.toggle("Configure a replacement rule", key=key + "replace"):
            _decide(root, case, key)
        else:
            _configure(root, case, key, False)
