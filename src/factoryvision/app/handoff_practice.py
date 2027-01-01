"""Read the synthetic 6B journal at a decision point. Practice cannot send an event."""

from dataclasses import dataclass
from uuid import uuid4

from factoryvision.app import language
from factoryvision.app.localized import st
from factoryvision.domain.handoff_simulation import State, Step, transition

_PREFIX = "fv_hc_practice_"
_RUN = _PREFIX + "run"
_CASE = _PREFIX + "case_"
_ATTEMPT = _PREFIX + "attempt"
_ANSWER = _PREFIX + "answer"

WAIT = "Wait for the matching live receipt"
RECEIVED = "Record that request 1 was received"
MISSING = "Record that request 1 was missing"
HOLD = "Keep request 1 pending under manual control"
REPLAY = "Send request 1 again"
RESUME = "Resume as soon as the connection returns"


@dataclass(frozen=True)
class Decision:
    after: str
    evidence: str
    choices: tuple[str, ...]
    answer: str
    explanation: str


DECISIONS = {
    "duplicate": Decision(
        "receipt_ignored",
        "Request 1 is active. The peer returned a receipt for request 2.",
        (REPLAY, WAIT, RECEIVED),
        WAIT,
        "Only the live receipt for request 1 closes it. A duplicate request is suppressed.",
    ),
    "link_loss": Decision(
        "manual_control",
        "After reconnection and takeover, a separate check confirms the peer received request 1.",
        (RECEIVED, RESUME, MISSING),
        RECEIVED,
        "Record the verified receipt first. Resuming the simulation takes a separate action.",
    ),
    "timeout": Decision(
        "manual_control",
        "After timeout and takeover, a separate check confirms the peer never received request 1.",
        (REPLAY, RECEIVED, MISSING),
        MISSING,
        "After reconciliation, explicitly resume. Only a new request number can be issued.",
    ),
    "restart_unresolved": Decision(
        "manual_control",
        "After restart and takeover, the only independent check concerns request 2.",
        (RESUME, HOLD, MISSING),
        HOLD,
        "Request 1 is still unresolved. The check for request 2 cannot clear it. Stay on hold.",
    ),
}

_HINT = {
    REPLAY: "A duplicate cannot establish whether the first request arrived.",
    RESUME: "A restored connection cannot resolve an uncertain request.",
    MISSING: "Check the number and the evidence before recording a missing request.",
    RECEIVED: "Confirm the same request number and a verified receipt before closing it.",
}
_RESULTS = {
    "manual_on_start": "Start in manual mode",
    "link_lost": "Link lost",
    "link_available": "Link available",
    "manual_control": "Operator took control",
    "resume_blocked": "Resume blocked",
    "simulation_enabled": "Simulation resumed",
    "duplicate_suppressed": "Duplicate suppressed",
    "request_blocked": "Request blocked",
    "review_requested": "Human review requested",
    "receipt_ignored": "Receipt ignored",
    "receipt_confirmed": "Matching receipt accepted",
    "outcome_unknown": "Timeout with unknown outcome",
    "reconciliation_blocked": "Reconciliation blocked",
    "verified_received": "Receipt independently confirmed",
    "verified_missing": "Absence independently confirmed",
}


def _checkpoint(case):
    """Stop at the first matching result, before the scripted resolution."""
    after = DECISIONS[case["scenario"]].after
    state = State()
    for index, event in enumerate(case["events"], 1):
        state, result = transition(state, Step(event["event"], event["number"]))
        if result == after:
            return index, state
    raise ValueError("Missing practice checkpoint.")


def reset():
    for key in list(st.session_state):
        if key.startswith(_PREFIX):
            del st.session_state[key]


def _forget_answer():
    st.session_state.pop(_ANSWER, None)


def _retry():
    _forget_answer()
    st.session_state[_ATTEMPT] = uuid4().hex


def _trace(events):
    for event in events:
        text = language.label(_RESULTS[event["result"]])
        if n := event["number"]:
            text = language.message("{} · Request {}", text, n)
        st.write(language.message("Step {} · {}", event["position"], text))


def render(cases, names, authorize):
    """Use only the current, server-generated journal. No writes or transitions on answer."""
    st.subheader("Practice a recovery decision")
    st.caption("Fictional handoff · Your answer cannot change the run or send a request.")
    # A new simulation can replace the exercise in a single Streamlit rerun.
    # Reusing the picker key would leave the previous label in the browser.
    if _RUN not in st.session_state:
        st.session_state[_RUN] = uuid4().hex
    name = st.selectbox(
        "Practice scenario",
        [row["scenario"] for row in cases],
        format_func=names.__getitem__,
        key=_CASE + st.session_state[_RUN],
        on_change=_retry,
    )
    case = next(row for row in cases if row["scenario"] == name)
    index, state = _checkpoint(case)
    question = DECISIONS[name]
    if _ATTEMPT not in st.session_state:
        _retry()
    token = st.session_state[_ATTEMPT]
    with st.container(horizontal=True):
        st.markdown("Manual mode" if state.manual else "Simulation active")
        st.markdown(language.message("Pending request {}", state.outstanding))
        if state.uncertain:
            st.markdown("Outcome unknown")
    st.write(question.evidence)
    with st.expander("Events so far", key=_PREFIX + "events_" + token):
        _trace(case["events"][:index])
    choice = st.radio(
        "What should happen next?",
        question.choices,
        index=None,
        key=_PREFIX + "choice_" + token,
        on_change=_forget_answer,
    )
    with st.container(horizontal=True):
        check = st.button(
            "Check my answer", key=_PREFIX + "check_" + token, disabled=choice is None
        )
        st.button("Try again", on_click=_retry, key=_PREFIX + "retry_" + token)
    if check and choice in question.choices:
        authorize()
        st.session_state[_ANSWER] = (name, token, choice)
    if st.session_state.get(_ANSWER) != (name, token, choice):
        return
    if choice != question.answer:
        st.warning(_HINT[choice])
        return
    st.success(question.explanation)
    with st.expander(
        "Remaining events in the simulation", expanded=True, key=_PREFIX + "outcome_" + token
    ):
        _trace(case["events"][index:])


def results():
    """Keep the original outcome out of view until requested for this attempt."""
    return st.expander(
        "Final handoff results", key=_PREFIX + "results_" + st.session_state[_ATTEMPT]
    )
