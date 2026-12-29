"""Bounded local workflow over an immutable visual observation."""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

MAX_CHANGES = 100
PRIORITIES = ("High", "Normal", "Low")
OUTCOMES = ("Agrees with result", "Disagrees with result", "Inconclusive")


class State(StrEnum):
    OPEN = "Open"
    REVIEW = "Under review"
    RESOLVED = "Resolved"
    REOPENED = "Reopened"


@dataclass(frozen=True)
class Plan:
    state: State
    team: int
    priority: str
    due: date
    outcome: str | None = None

    @property
    def pending(self):
        return self.state != State.RESOLVED

    def overdue(self, today):
        return self.pending and self.due < today


@dataclass(frozen=True)
class Change:
    stamp: int
    plan: Plan


def day(stamp):
    return date(1970, 1, 1) + timedelta(microseconds=stamp)


def options(previous):
    if previous is None:
        return (State.OPEN,)
    if previous.state == State.RESOLVED:
        return (State.REOPENED,)
    if previous.state == State.REVIEW:
        return (State.REVIEW, State.RESOLVED)
    return (previous.state, State.REVIEW)


def problem(previous, plan, today, expires, count):
    """Apply the same rules to a proposed change and to every stored revision."""
    if (
        type(plan) is not Plan
        or type(plan.state) is not State
        or plan.state not in options(previous)
    ):
        return "Choose an available follow-up step."
    if type(plan.team) is not int or not 1 <= plan.team <= 9999:
        return "Use an anonymous team number from 1 to 9999."
    if type(plan.priority) is not str or plan.priority not in PRIORITIES:
        return "Select a priority."
    if type(plan.due) is not date or plan.due >= day(expires):
        return "Choose a due date before the case expiry date."
    if plan == previous:
        return "Change the assignment, priority, date or status before saving."
    if plan.pending:
        if plan.outcome is not None:
            return "Only a resolution can record an outcome."
        if plan.due < today and (
            previous is None or not previous.pending or plan.due != previous.due
        ):
            return "Choose today or a later UTC date for a new deadline."
        reserve = 1 if plan.state == State.REVIEW else 2
    else:
        if type(plan.outcome) is not str or plan.outcome not in OUTCOMES:
            return "Choose the review outcome."
        if (plan.team, plan.priority, plan.due) != (previous.team, previous.priority, previous.due):
            return "Resolve against the existing assignment and deadline."
        reserve = 0
    if count + 1 + reserve > MAX_CHANGES:
        return "Follow-up limit reached. Remaining space is reserved for review and resolution."
    return None
