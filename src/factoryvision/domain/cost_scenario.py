"""Expected shift costs under explicit, hypothetical error rates."""

import json
import re
from dataclasses import dataclass, replace
from decimal import Decimal
from itertools import product
from math import ceil


@dataclass(frozen=True, slots=True)
class Scenario:
    volume: int
    defect_percent: Decimal
    miss_percent: Decimal
    alarm_percent: Decimal
    miss_cost: Decimal
    alarm_cost: Decimal

    def __post_init__(self):
        if type(self.volume) is not int or not 1 <= self.volume <= 10_000_000:
            raise ValueError("Enter a shift volume from 1 to 10,000,000.")
        for rate in (self.defect_percent, self.miss_percent, self.alarm_percent):
            if not isinstance(rate, Decimal) or not rate.is_finite() or not 0 <= rate <= 100:
                raise ValueError("Percentages must fall between 0 and 100.")
        for cost in (self.miss_cost, self.alarm_cost):
            if not isinstance(cost, Decimal) or not cost.is_finite() or not 0 <= cost <= 1_000_000:
                raise ValueError("Unit costs must fall between €0 and €1,000,000.")

    @property
    def defective(self):
        return self.volume * self.defect_percent / 100

    @property
    def missed(self):
        return self.defective * self.miss_percent / 100

    @property
    def false_alarms(self):
        return (self.volume - self.defective) * self.alarm_percent / 100

    @property
    def missed_eur(self):
        return self.missed * self.miss_cost

    @property
    def alarms_eur(self):
        return self.false_alarms * self.alarm_cost

    @property
    def total(self):
        return self.missed_eur + self.alarms_eur

    def alternative(self, *, miss_percent: Decimal, alarm_percent: Decimal) -> "Scenario":
        return replace(self, miss_percent=miss_percent, alarm_percent=alarm_percent)

    def max_alarm_percent(self, budget: Decimal) -> Decimal | None:
        """Largest rate on a 0.01 percentage-point grid within the shift budget.

        None means even zero alarms exceeds the budget. A zero coefficient
        permits all rates if the misses alone are affordable.
        """
        remaining = budget - self.missed_eur
        if remaining < 0:
            return None
        exposure = (self.volume - self.defective) * self.alarm_cost
        if remaining >= exposure:
            return Decimal(100)
        # Truncate rather than round up through the budget boundary.
        return (remaining * 10_000 // exposure) / 100


def _figures(case: Scenario) -> dict:
    return {
        "miss_percent_of_defective": str(case.miss_percent),
        "false_alarm_percent_of_good": str(case.alarm_percent),
        "expected_misses": str(case.missed),
        "expected_false_alarms": str(case.false_alarms),
        "missed_eur": str(case.missed_eur),
        "false_alarms_eur": str(case.alarms_eur),
        "total_eur": str(case.total),
    }


def _shared_shift(a: Scenario, b: Scenario) -> None:
    if a.alternative(miss_percent=b.miss_percent, alarm_percent=b.alarm_percent) != b:
        raise ValueError("Both scenarios must share volume, prevalence and unit costs.")


def _comparison(a: Scenario, b: Scenario) -> dict:
    _shared_shift(a, b)
    limit = b.max_alarm_percent(a.total)
    return {
        "schema": "hypothetical-shift-v1",
        "notice": "Illustrative assumptions only. No model performance or observed results.",
        "items_per_shift": a.volume,
        "defective_percent": str(a.defect_percent),
        "eur_per_miss": str(a.miss_cost),
        "eur_per_false_alarm": str(a.alarm_cost),
        "A": _figures(a),
        "B": _figures(b),
        "B_minus_A_eur": str(b.total - a.total),
        "max_B_false_alarm_percent_within_A_cost": None if limit is None else str(limit),
        "rate_step_percentage_points": "0.01",
    }


def comparison_json(a: Scenario, b: Scenario) -> bytes:
    """Self-contained hypothetical amounts. Decimal strings avoid binary rounding."""
    return (json.dumps(_comparison(a, b), indent=2, allow_nan=False) + "\n").encode()


@dataclass(frozen=True, slots=True)
class ReviewPlan:
    """Each reviewer works independently and completes whole alerts."""

    reviewers: int
    minutes_each: int
    seconds_per_alert: int

    def __post_init__(self):
        if type(self.reviewers) is not int or not 1 <= self.reviewers <= 100:
            raise ValueError("Choose 1 to 100 reviewers.")
        if type(self.minutes_each) is not int or not 0 <= self.minutes_each <= 1440:
            raise ValueError("Choose 0 to 1,440 available minutes per reviewer.")
        if type(self.seconds_per_alert) is not int or not 1 <= self.seconds_per_alert <= 3600:
            raise ValueError("Choose 1 to 3,600 seconds per alert.")

    @property
    def capacity(self) -> int:
        return self.reviewers * (60 * self.minutes_each // self.seconds_per_alert)

    def demand(self, case: Scenario) -> "ReviewDemand":
        detected = case.defective - case.missed
        alerts = detected + case.false_alarms
        # Size for the mean load. A fractional final review needs a whole slot.
        slots_each = (ceil(alerts) + self.reviewers - 1) // self.reviewers
        minutes = (slots_each * self.seconds_per_alert + 59) // 60
        return ReviewDemand(detected, case.false_alarms, alerts, alerts - self.capacity, minutes)


@dataclass(frozen=True, slots=True)
class ReviewDemand:
    flagged_defects: Decimal
    false_alarms: Decimal
    alerts: Decimal
    above_capacity: Decimal
    minutes_each_needed: int


@dataclass(frozen=True, slots=True)
class ReviewTimes:
    """Whole seconds from a bounded, anonymous sample. Keep only the summary."""

    count: int
    mean_ceil: int
    p90: int

    def __post_init__(self):
        if not (
            type(self.count) is int
            and 2 <= self.count <= 100
            and all(type(n) is int and 1 <= n <= 3600 for n in (self.mean_ceil, self.p90))
        ):
            raise ValueError("Check the review times.")

    @classmethod
    def parse(cls, text):
        if type(text) is not str or len(text) > 1024 or not re.fullmatch(r"[0-9 \t\r\n]+", text):
            raise ValueError("Check the review times.")
        fields = text.split()
        if not 2 <= len(fields) <= 100 or any(
            not re.fullmatch(r"[1-9][0-9]{0,3}", s) for s in fields
        ):
            raise ValueError("Check the review times.")
        times = sorted(map(int, fields))
        if times[-1] > 3600:
            raise ValueError("Check the review times.")
        n = len(times)
        return cls(n, (sum(times) + n - 1) // n, times[(9 * n - 1) // 10])

    def seconds(self, basis):
        if basis not in ("mean_ceil", "p90"):
            raise ValueError("Choose a review time statistic.")
        return self.mean_ceil if basis == "mean_ceil" else self.p90


def review_capacity_json(a: Scenario, b: Scenario, plan: ReviewPlan, *, timing=None) -> bytes:
    def figures(case):
        demand = plan.demand(case)
        return {
            "expected_flagged_defects": str(demand.flagged_defects),
            "expected_false_alarms": str(demand.false_alarms),
            "expected_alerts": str(demand.alerts),
            "expected_alerts_minus_capacity": str(demand.above_capacity),
            "minutes_each_needed_for_mean": demand.minutes_each_needed,
        }

    document = {
        "schema": "hypothetical-review-capacity-v1",
        "notice": "Mean demand only. Actual queues and labour costs are outside this calculation.",
        "assumptions": "One review per flagged item. Whole reviews per person, equal time budgets.",
        "baseline": _comparison(a, b),
        "reviewers": plan.reviewers,
        "minutes_each": plan.minutes_each,
        "seconds_per_alert": plan.seconds_per_alert,
        "capacity_per_shift": plan.capacity,
        "A": figures(a),
        "B": figures(b),
    }
    if timing is not None:
        sample, basis = timing
        if type(sample) is not ReviewTimes or sample.seconds(basis) != plan.seconds_per_alert:
            raise ValueError("Check the selected review duration.")
        document["schema"] = "hypothetical-timed-review-capacity-v1"
        document["timing"] = {
            "source": "user_entered",
            "completed": sample.count,
            "mean_seconds_rounded_up": sample.mean_ceil,
            "p90_seconds_nearest_rank": sample.p90,
            "basis": basis,
        }
    return (json.dumps(document, indent=2, allow_nan=False) + "\n").encode()


@dataclass(frozen=True, slots=True)
class CostPoint:
    percent: Decimal
    a_eur: Decimal
    b_eur: Decimal

    @property
    def delta(self):
        return self.b_eur - self.a_eur


def sensitivity(a: Scenario, b: Scenario) -> tuple[CostPoint, ...]:
    """Bracket the inclusive B <= A range on a 0.01 percentage-point grid.

    With fixed rates and unit costs B minus A is affine in the defective share.
    Test grid points directly so rounding a crossing cannot extend the range.
    """
    _shared_shift(a, b)

    def point(p):
        return CostPoint(p, replace(a, defect_percent=p).total, replace(b, defect_percent=p).total)

    start, stop = 0, 10_000
    first, last = point(Decimal(0)), point(Decimal(100))
    samples = [first, point(a.defect_percent), last]
    if (first.delta <= 0) != (last.delta <= 0):
        while stop - start > 1:
            mid = (start + stop) // 2
            test = point(Decimal(mid) / 100)
            if (test.delta <= 0) == (first.delta <= 0):
                start = mid
            else:
                stop = mid
        samples.extend((point(Decimal(start) / 100), point(Decimal(stop) / 100)))
    return tuple(sorted(set(samples), key=lambda p: p.percent))


def sensitivity_json(a: Scenario, b: Scenario) -> bytes:
    samples = sensitivity(a, b)
    document = {
        "schema": "hypothetical-prevalence-v1",
        "notice": "Only the assumed defective share changes. No measured model performance.",
        "baseline": _comparison(a, b),
        "step_percentage_points": "0.01",
        "samples": [
            {
                "defective_percent": str(row.percent),
                "A_eur": str(row.a_eur),
                "B_eur": str(row.b_eur),
                "B_minus_A_eur": str(row.delta),
                "B_within_A": row.delta <= 0,
            }
            for row in samples
        ],
    }
    return (json.dumps(document, indent=2, allow_nan=False) + "\n").encode()


@dataclass(frozen=True, slots=True)
class RateMargins:
    """Symmetric percentage points, clipped where a rate would leave 0–100%."""

    defective: Decimal
    miss: Decimal
    alarm: Decimal

    def __post_init__(self):
        for value in (self.defective, self.miss, self.alarm):
            if not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value <= 100:
                raise ValueError("Choose margins between 0 and 100 percentage points.")


@dataclass(frozen=True, slots=True)
class ShiftPair:
    a: Scenario
    b: Scenario

    @property
    def delta(self):
        return self.b.total - self.a.total


@dataclass(frozen=True, slots=True)
class CostRange:
    minimum: ShiftPair
    maximum: ShiftPair

    @property
    def conclusion(self):
        low, high = self.minimum.delta, self.maximum.delta
        if low == high == 0:
            return "A and B cost the same throughout the ranges."
        if high < 0:
            return "B costs less throughout the ranges."
        if low > 0:
            return "A costs less throughout the ranges."
        if high == 0:
            return "B costs less or ties within the ranges."
        if low == 0:
            return "A costs less or ties within the ranges."
        return "Either scenario can cost less within the ranges."


def rate_range(a: Scenario, b: Scenario, margins: RateMargins) -> CostRange:
    """B−A is affine in each rate separately. Extrema occur at box corners."""
    _shared_shift(a, b)

    def ends(value, margin):
        return max(Decimal(0), value - margin), min(Decimal(100), value + margin)

    corners = product(
        ends(a.defect_percent, margins.defective),
        ends(a.miss_percent, margins.miss),
        ends(a.alarm_percent, margins.alarm),
        ends(b.miss_percent, margins.miss),
        ends(b.alarm_percent, margins.alarm),
    )
    pairs = [
        ShiftPair(
            replace(a, defect_percent=p, miss_percent=ma, alarm_percent=fa),
            replace(b, defect_percent=p, miss_percent=mb, alarm_percent=fb),
        )
        for p, ma, fa, mb, fb in corners
    ]
    return CostRange(min(pairs, key=lambda x: x.delta), max(pairs, key=lambda x: x.delta))


def ranges_json(a: Scenario, b: Scenario, margins: RateMargins) -> bytes:
    span = rate_range(a, b, margins)
    document = {
        "schema": "hypothetical-rate-ranges-v1",
        "notice": "Hypothetical bounds only. No confidence level or measured model rates.",
        "assumptions": "Shared defect rate. Independent error ranges clipped to 0–100%.",
        "baseline": _comparison(a, b),
        "plus_minus_percentage_points": {
            "defective": str(margins.defective),
            "miss": str(margins.miss),
            "alarm": str(margins.alarm),
        },
        "minimum_B_minus_A": _comparison(span.minimum.a, span.minimum.b),
        "maximum_B_minus_A": _comparison(span.maximum.a, span.maximum.b),
        "conclusion": span.conclusion,
    }
    return (json.dumps(document, indent=2, allow_nan=False) + "\n").encode()
