"""Session-only worksheet for the attended Metal V1 protocol and isolated rehearsals."""

import json
from dataclasses import dataclass, replace

ROLES = ("owner", "operator", "supervisor")
ATTENDED = ("operator", "supervisor")
REASONS = (
    "Permission missing or withdrawn",
    "Part identity or evidence missing",
    "Unsafe or changed setup",
    "Camera or station unavailable",
    "Reviewer unavailable",
    "Another series failed or precision is uncertain",
    "Site stop rule reached",
)
LIMIT = "Reference outside the agreed limits"


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    example: int
    minimum: int = 0


@dataclass(frozen=True)
class Stage:
    key: str
    title: str
    instruction: str
    checks: tuple[str, ...]
    fields: tuple[Field, ...] = ()


def _lot(key, title, example):
    return Stage(
        key,
        title,
        "Use the independent log for this lot. Count each initial part once. Keep obscured "
        "views unresolved and count retakes separately.",
        (
            "Product, face, orientation and setup match the plan. Part identities are "
            "unique across both lots.",
            "The sampling plan is met. I checked the source findings, zone boundaries and "
            "any repairs against the log.",
        ),
        (
            Field("lot_code", "Anonymous lot number", example, 1),
            Field("parts", "Distinct initial parts", 10, 1),
            Field("suspected", "Parts with a suspected scratch", 3),
            Field("unassessable", "Parts unable to assess", 1),
            Field("clear", "Parts with no visible scratch", 6),
            Field("retakes", "Additional captures", 2),
            Field("handling_s", "Total handling time including retakes (s)", 420, 1),
            Field("waiting_s", "Total wait for review (s)", 95),
        ),
    )


STAGES = (
    Stage(
        "plan",
        "Scope and permissions",
        "Use the agreed first-use sheet. Keep the actual IDs and signed decisions in the "
        "site log. Set limits before looking at measurements.",
        (
            "The part revision, required face, inspection area, smallest referral and "
            "permitted machining marks are defined.",
            "A present operator, separate reviewer and quality lead have site approval. "
            "Capture, access, retention and disposal are authorized.",
            "Sampling, error costs, review capacity, response time, escalation and manual "
            "fallback are agreed.",
        ),
        (
            Field("max_error_um", "Maximum absolute error (μm)", 50),
            Field("max_range_um", "Maximum range of three readings (μm)", 60),
            Field("budget_s", "Handling budget per part (s)", 60, 1),
        ),
    ),
    Stage(
        "bench",
        "Bench and golden reference",
        "In manual MetalParts inspection, use the matte aluminium profile. Record the setup "
        "externally before changing views.",
        (
            "The fixed camera, fixture, distance, exposure, focus and lighting are "
            "recorded. Only the approved target is in frame.",
            "Identity, full coverage, contrast and glare were checked. No quality warning remains.",
            "The approved golden reference and a fresh view share the setup. Alignment and "
            "differences were reviewed visually.",
        ),
    ),
    Stage(
        "scale",
        "Scale and repeatability",
        "Leaving Inspect clears the golden reference. Use a fresh view and Check measurement "
        "repeatability on an independent straight mark. Enter one series in μm (1 mm = 1,000 μm).",
        (
            "Both axes were verified across the field. The known mark is separate from the "
            "calibration spans.",
            "Three independent redraws used the same mark, crop and scale. The midpoints "
            "and directions were checked.",
        ),
        (
            Field("nominal_um", "Known length (μm)", 10000, 1),
            Field("first_um", "Reading 1 (μm)", 9990, 1),
            Field("second_um", "Reading 2 (μm)", 10000, 1),
            Field("third_um", "Reading 3 (μm)", 10020, 1),
        ),
    ),
    _lot("lot_a", "First production lot", 101),
    _lot("lot_b", "Second production lot", 102),
    Stage(
        "review",
        "Agreement and warnings",
        "Compare independent observations before discussing differences. Use Reports to "
        "inspect source traces, recurring zones and warning history.",
        (
            "Two people independently checked the planned parts, including difficult views. "
            "Disagreements and exceptions follow the escalation procedure.",
            "The two lot maps, nearby and crossing marks, missing evidence and warnings "
            "were reconciled with source records.",
        ),
        (
            Field("paired", "Distinct parts reviewed by both people", 12, 1),
            Field("disagreed", "Parts with different initial observations", 1),
            Field("open", "Parts awaiting a decision", 1),
            Field("missed", "Missed patterns in the independent log", 0),
            Field("unnecessary", "Unnecessary warnings", 1),
            Field("exceptions", "Documented exceptions", 0),
        ),
    ),
    Stage(
        "handover",
        "Quality handover",
        "Hand the worksheet and the independent records to the quality lead. Keep "
        "unresolved parts on the manual route. Only site quality can document a decision.",
        (
            "Both pages of the Greek and English draft reports match the case revision, "
            "findings and units. Paper handling and signatory authority were checked.",
            "The active instruction, exception history, unresolved work and manual fallback "
            "were reviewed with the receiving person.",
            "The site log identifies who owns the next decision and when it is due.",
        ),
    ),
)


def _require(condition, message="Complete all required checks and numeric fields."):
    if not condition:
        raise ValueError(message)


def measurement(data):
    known = data["nominal_um"]
    values = [data[k] for k in ("first_um", "second_um", "third_um")]
    errors = [value - known for value in values]
    return {
        "signed_errors_um": errors,
        "max_abs_error_um": max(map(abs, errors)),
        "range_um": max(values) - min(values),
    }


def _row(stage, values, previous):
    _require(len(values) == len(stage.fields))
    result = {}
    for field, value in zip(stage.fields, values, strict=True):
        _require(type(value) is int and field.minimum <= value <= 9999999)
        result[field.name] = value
    if stage.key in ("lot_a", "lot_b"):
        _require(
            result["parts"] == result["suspected"] + result["clear"] + result["unassessable"],
            "The three outcomes must add up to the number of distinct parts.",
        )
        if stage.key == "lot_b":
            _require(
                result["lot_code"] != previous["lot_a"]["lot_code"],
                "Use a different lot number for the second lot.",
            )
    if stage.key == "review":
        count = previous["lot_a"]["parts"] + previous["lot_b"]["parts"]
        _require(
            result["disagreed"] <= result["paired"] <= count and result["open"] <= count,
            "Check paired observations, disagreements and open parts against both lot totals.",
        )
    return result


@dataclass(frozen=True)
class Trial:
    """Only confirmed steps are retained. Ordered, bounded values exclude free text."""

    attended: bool = False
    rows: tuple[tuple[int, ...], ...] = ()
    pauses: tuple[int, ...] = ()
    paused: bool = False
    stopped: str = ""
    fallback: bool = False
    scale_reviewed: bool = False

    @property
    def step(self):
        return len(self.rows)

    @property
    def active(self):
        return not self.stopped and not self.paused and self.step < len(STAGES)

    @property
    def needs_scale_review(self):
        return self.step == 3 and not self.scale_reviewed and not self.stopped

    def confirm_scale(self, confirmed):
        _require(self.active and self.needs_scale_review and confirmed is True)
        return replace(self, scale_reviewed=True)

    def data(self):
        result = {}
        for stage, row in zip(STAGES[: self.step], self.rows, strict=True):
            result[stage.key] = _row(stage, row, result)
        return result

    def advance(self, step, values, checks):
        _require(self.active and self.step == step and not self.needs_scale_review)
        stage = STAGES[step]
        _require(len(checks) == len(stage.checks) and all(c is True for c in checks))
        prior = self.data()
        row = _row(stage, values, prior)
        reason = ""
        if stage.key == "scale":
            result = measurement(row)
            plan = prior["plan"]
            if (
                result["max_abs_error_um"] > plan["max_error_um"]
                or result["range_um"] > plan["max_range_um"]
            ):
                reason = LIMIT
        return replace(self, rows=self.rows + (tuple(values),), stopped=reason)

    def pause(self):
        _require(self.active)
        return replace(self, pauses=(*self.pauses, self.step), paused=True)

    def resume(self, confirmed):
        _require(self.paused and confirmed is True and not self.stopped)
        return replace(self, paused=False)

    def stop(self, reason):
        _require((self.active or self.paused) and reason in REASONS)
        return replace(self, paused=False, stopped=reason)

    def acknowledge(self):
        _require(self.stopped and not self.fallback)
        return replace(self, fallback=True)

    def summary(self):
        rows = self.data()
        result = {}
        if "scale" in rows:
            result.update(measurement(rows["scale"]))
        lots = [rows[key] for key in ("lot_a", "lot_b") if key in rows]
        if lots:
            for name in (
                "parts",
                "suspected",
                "clear",
                "unassessable",
                "retakes",
                "handling_s",
                "waiting_s",
            ):
                result[name] = sum(lot[name] for lot in lots)
            result["over_budget_lots"] = [
                lot["lot_code"]
                for lot in lots
                if lot["handling_s"] > rows["plan"]["budget_s"] * lot["parts"]
            ]
        if "review" in rows:
            result["agreeing"] = rows["review"]["paired"] - rows["review"]["disagreed"]
        return result

    def encode(self, role):
        if role not in ("owner", "supervisor") or self.attended and role != "supervisor":
            raise PermissionError
        status = (
            "stopped"
            if self.stopped
            else "paused"
            if self.paused
            else "incomplete"
            if self.active
            else "awaiting_quality_review"
            if self.attended
            else "rehearsal_complete"
        )
        return json.dumps(
            {
                "format": "factoryvision.physical-testing.v1",
                "mode": "attended_declarations" if self.attended else "synthetic_rehearsal",
                "status": status,
                "scope": "Unverified. No acceptance, calibration, certification or release.",
                "confirmed_steps": self.data(),
                "declarations": {s.key: s.checks for s in STAGES[: self.step]},
                "summary": self.summary(),
                "source_precision_and_other_series_confirmed": self.scale_reviewed,
                "pauses_before": [STAGES[n].key for n in self.pauses],
                "stop_reason": self.stopped or None,
                "manual_fallback_acknowledged_after_stop": self.fallback,
                "remaining_steps": [s.key for s in STAGES[self.step :]],
            },
            allow_nan=False,
            indent=2,
        ).encode("ascii")
