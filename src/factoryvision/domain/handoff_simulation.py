"""6B tabletop exercise. No device, inference input, executable command or adapter."""

from dataclasses import dataclass, replace

MAX_EVENTS = 128
# The only simulated operation is a numbered request for a human review.
ACTORS = {
    "boot": "host",
    "connect": "link",
    "disconnect": "link",
    "timeout": "host",
    "takeover": "operator",
    "resume": "operator",
    "request_review": "operator",
    "receipt": "peer",
    "verified_received": "operator",
    "verified_missing": "operator",
}
NUMBERED = {"request_review", "receipt", "verified_received", "verified_missing", "timeout"}


@dataclass(frozen=True, slots=True)
class State:
    connected: bool = False
    manual: bool = True
    last_issued: int = 0
    outstanding: int = 0
    uncertain: bool = False
    takeover: bool = False


@dataclass(frozen=True, slots=True)
class Step:
    event: str
    number: int = 0

    def __post_init__(self):
        if (
            type(self.event) is not str
            or self.event not in ACTORS
            or type(self.number) is not int
            or not 0 <= self.number <= MAX_EVENTS
            or (self.number > 0) != (self.event in NUMBERED)
        ):
            raise ValueError("Invalid simulation step.")


def _hold(state, connected):
    return replace(
        state, connected=connected, manual=True, uncertain=bool(state.outstanding), takeover=False
    )


def transition(state: State, step: Step):
    """Return a new simulation state and the audit result, without performing I/O."""
    if type(step) is not Step:
        raise ValueError("Invalid simulation step.")
    kind, number = step.event, step.number
    if kind == "boot":
        return _hold(state, False), "manual_on_start"
    if kind == "disconnect":
        return _hold(state, False), "link_lost"
    if kind == "connect":
        return replace(state, connected=True), "link_available"
    if kind == "takeover":
        return replace(_hold(state, state.connected), takeover=True), "manual_control"
    if kind == "resume":
        if not state.connected or state.outstanding:
            return state, "resume_blocked"
        return replace(state, manual=False, takeover=False), "simulation_enabled"
    if kind == "request_review":
        if number <= state.last_issued:
            return state, "duplicate_suppressed"
        if (
            number != state.last_issued + 1
            or state.manual
            or not state.connected
            or state.outstanding
        ):
            return state, "request_blocked"
        return replace(state, last_issued=number, outstanding=number), "review_requested"
    if kind == "receipt":
        if number != state.outstanding or state.manual or not state.connected:
            return state, "receipt_ignored"
        return replace(state, outstanding=0), "receipt_confirmed"
    if kind == "timeout":
        if number != state.outstanding or state.uncertain:
            return state, "timeout_ignored"
        return _hold(state, state.connected), "outcome_unknown"
    if not (state.takeover and state.uncertain and state.manual and number == state.outstanding):
        return state, "reconciliation_blocked"
    return replace(state, outstanding=0, uncertain=False), kind
