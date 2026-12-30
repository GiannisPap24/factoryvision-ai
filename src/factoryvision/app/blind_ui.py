"""An isolated crop-only route and a separate supervisor results panel."""

from collections import Counter
from hashlib import sha256

from factoryvision.app import language, manual_ui
from factoryvision.app.localized import st
from factoryvision.inference import blind_review as blind
from factoryvision.inference import inspection_access as access
from factoryvision.inference import visual_store as store


def _receipt(root, token):
    st.success("Observation committed. It cannot be edited.")
    if st.toggle("Check for completed review", key="blind_reveal_" + token):
        item = blind.reveal(root, token)
        if item is None:
            st.info("Evidence stays hidden until the review is complete.")
        else:
            st.markdown("**Recorded observations**")
            for n, obs in enumerate(item.observations, 1):
                st.write(f"{n} · {obs.defect} · {obs.severity}")
            flag = {
                None: "No binary decision",
                True: "Above threshold",
                False: "At or below threshold",
            }
            st.write(f"Saved model evidence · {item.model} · {item.score:.8f} · {flag[item.flag]}")
            st.caption("Model evidence describes the original input. The reviewer saw only a crop.")
    if st.button("Next blind review"):
        st.session_state.pop("blind_receipt")
        st.rerun()


def _skip(identifier):
    st.session_state["blind_skipped"] = (*st.session_state.get("blind_skipped", ()), identifier)


def _pending():
    st.session_state["blind_attempt"] = True


def session(root):
    st.title("Blind review")
    st.caption(
        "Only the retained crop is shown. Skip familiar, unsuitable or previously discussed cases."
    )
    try:
        if receipt := st.session_state.get("blind_receipt"):
            _receipt(root, receipt)
            return
        attempted = st.session_state.pop("blind_attempt", False)
        skipped = st.session_state.get("blind_skipped", ())
        item = blind.offer(root, skipped)
        if not item:
            if attempted:
                st.warning("The review changed. No observation saved.")
            st.info("No eligible crops for this session.")
            st.button("Refresh blind queue")
            return
        token = item.token
        st.image(
            item.region,
            caption="Review region",
            alt="Unannotated region for independent review",
            width=min(item.region.width, 256),
            output_format="PNG",
        )
        st.button("Skip this crop", key=token + "skip", on_click=_skip, args=(item.identifier,))
        obs = manual_ui._observation("blind_" + token)
        if obs:
            key = sha256(repr((token, obs)).encode()).hexdigest()
            unseen = st.checkbox(
                "I have not seen a result or earlier assessment for this item.", key=key + "unseen"
            )
            confirm = st.checkbox(
                "Commit my observation with my account and time. I cannot revise it.",
                key=key + "confirm",
            )
            if st.button(
                "Commit observation",
                key=key + "commit",
                disabled=not (unseen and confirm),
                type="primary",
                on_click=_pending,
            ):
                receipt = blind.commit(root, token, obs, unexposed=unseen, confirmed=confirm)
                st.session_state.pop("blind_attempt", None)
                st.session_state["blind_receipt"] = receipt
                st.rerun()
        if attempted:
            st.warning("The review changed. No observation saved.")
    except store.StorageError:
        st.warning("Review unavailable. Check the original station and refresh.")
        if st.button("Return to blind queue"):
            st.session_state.pop("blind_receipt", None)
            st.rerun()


def _result(result):
    st.write(f"{result.outcome} · {'Two reviewers' if result.needs_two else 'One reviewer'}")
    for n, answer in enumerate(result.answers, 1):
        obs = answer.observation
        st.write(f"{n} · {obs.defect} · {obs.severity}")
        st.caption(language.Literal(f"{answer.actor} · {store.utc(answer.stamp)}"))


def manage(root, entry, token):
    if not (access.actor() and access.can("blind_request")):
        return
    if not st.toggle("Blind review request", key="blind_manage_" + entry.key):
        return
    report = blind.results(root, token)
    if entry.key in report:
        _result(report[entry.key])
        return
    if not entry.production or not entry.has_crop:
        st.info("A production link and unexpired original crop are required.")
        return
    st.caption(
        "Reviewers must use Blind review at station login. The requester and source "
        "account cannot review. Two reviews need two other eligible accounts."
    )
    count = st.radio(
        "Independent observations", ["Two", "One"], key="blind_count_" + entry.key, horizontal=True
    )
    permitted = st.checkbox(
        "I may share this crop for blind review and retain observations until case expiry.",
        key="blind_allow_" + token + count + entry.key,
    )
    if st.button(
        "Request blind review",
        key="blind_send_" + token + entry.key,
        type="primary",
        disabled=not permitted,
    ):
        blind.request(root, entry.key, token, paired=count == "Two", permitted=permitted)
        st.session_state["fv_follow_selection"] = entry.key
        st.session_state["fv_visual_message"] = "Blind review requested. Sign out before handover."
        st.rerun()


def reports(root):
    if not (access.actor() and access.can("blind_results")):
        return
    with st.container(border=True, gap="small"):
        st.subheader("Reviewer agreement")
        st.caption("Retained blind reviews only. Ordinary second opinions are separate.")
        if not st.toggle("Open reviewer agreement", key="fv_blind_report"):
            return
        st.button("Refresh agreement")
        try:
            results = blind.results(root)
        except store.StorageError:
            st.warning("Agreement unavailable. Check the retained cases.")
            return
        if not results:
            st.info("No requests yet. Open a traced Visual memory case to request blind review.")
            return
        totals = Counter(r.outcome for r in results.values())
        paired = sum(r.needs_two for r in results.values())
        comparable = totals[blind.MATCH] + totals[blind.DIFFERENT] + totals[blind.SEVERITY]
        completed = comparable + totals[blind.UNCERTAIN]
        st.write(
            f"{len(results)} requests · {paired} paired · {completed} completed pairs · "
            f"{comparable} comparable"
        )
        if comparable:
            diff = comparable - totals[blind.MATCH]
            st.write(f"Disagreement · {diff}/{comparable} ({diff / comparable:.1%})")
        else:
            st.info("No comparable pairs. Disagreement is unavailable.")
        st.table(
            [
                {"Outcome": label, "Cases": totals[label]}
                for label in (
                    blind.MATCH,
                    blind.SEVERITY,
                    blind.DIFFERENT,
                    blind.UNCERTAIN,
                    blind.SINGLE,
                    blind.PENDING,
                    blind.CLOSED,
                )
            ]
        )
        st.caption(
            "Only comparable pairs enter the percentage. A different type takes precedence "
            "over severity. Unclear observations and unresolved severity for matching "
            "defects are inconclusive. Neither reading establishes ground truth."
        )
        key = st.selectbox("Review request", list(results), format_func=lambda k: k[:12])
        st.text(f"Case · {key}")
        _result(results[key])
