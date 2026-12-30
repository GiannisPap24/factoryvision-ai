"""Descriptive batch views and independent operator scenarios."""

from collections import defaultdict
from decimal import Decimal

import numpy as np

from factoryvision import two_view_demo
from factoryvision.app.localized import st
from factoryvision.domain.cost_scenario import (
    RateMargins,
    ReviewPlan,
    ReviewTimes,
    Scenario,
    comparison_json,
    ranges_json,
    rate_range,
    review_capacity_json,
    sensitivity,
    sensitivity_json,
)
from factoryvision.inference.recurrence import count_regions, regional_intensity, summarize_frame

_VERTICAL = ("Top", "Middle", "Bottom")
_HORIZONTAL = ("left", "center", "right")


def _region(cell):
    return f"{_VERTICAL[cell // 3]} {_HORIZONTAL[cell % 3]}"


def _location(vote):
    if vote.duplicate_of is not None:
        return "Duplicate"
    return "No unique peak region" if vote.cell is None else _region(vote.cell)


def _contributions(summary, labels, key):
    rows = []
    for label, vote in zip(labels, summary.votes, strict=True):
        if vote.duplicate_of is not None:
            result = f"Duplicate of {labels[vote.duplicate_of]}"
        else:
            result = _location(vote)
        rows.append(
            {
                "Input": label,
                "Counted": "Yes" if vote.cell is not None else "No",
                "Reason or region": result,
            }
        )
    with (
        st.expander("Frame contributions", type="compact"),
        st.container(key=f"fv-table-peak-{key}"),
    ):
        st.table(rows)


def region_grid(frames, labels, key):
    summary = count_regions(frames)
    total = sum(summary.counts)
    st.caption(
        f"{total} of {len(frames)} frames counted · {summary.duplicates} duplicate RGB "
        f"· {summary.ambiguous} without a unique peak region"
    )
    if total < 2:
        st.caption("At least two distinct frames with localized peaks are needed.")
        _contributions(summary, labels, key)
        return summary
    if summary.repeated_leaders:
        names = ", ".join(_region(i) for i in summary.repeated_leaders)
        qualifier = " each" if len(summary.repeated_leaders) > 1 else ""
        st.markdown(f"**{names}** · {max(summary.counts)} of {total} counted frames{qualifier}")
    else:
        st.caption("No region received more than one vote.")
    _grid(summary.counts, "Frame", "Peak locations in the image frame")
    st.caption(
        "Each counted image contributes once. Percentages use counted frames. "
        "Peaks can reflect lighting, framing or background. Confirm alignment before "
        "interpreting a recurring location on a part."
    )
    _contributions(summary, labels, key)
    return summary


def _grid(counts, corner, label_text):
    total = sum(counts)
    rows = []
    for i, label in enumerate(_VERTICAL):
        cells = []
        for count in counts[i * 3 : i * 3 + 3]:
            share = count / total
            cells.append(
                f'<td class="fv-share-{round(share * 4)}">{count} <small>{share:.0%}</small></td>'
            )
        rows.append(f'<tr><th scope="row">{label}</th>{"".join(cells)}</tr>')
    st.html(
        f'<table class="fv-region-grid" aria-label="{label_text}">'
        f'<thead><tr><th scope="col">{corner}</th><th scope="col">Left</th>'
        '<th scope="col">Center</th><th scope="col">Right</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table>"
    )


def _intensity(frames, labels, key):
    if not st.toggle("Compare regional intensity", key=key + "intensity"):
        return
    summary = regional_intensity(frames)
    st.caption(
        f"Raw means · {len(summary.indices)} of {len(frames)} frames included · "
        f"{summary.duplicates} duplicate RGB · {summary.missing} unavailable. "
        "Flat maps and tied peaks contribute when their values are usable."
    )
    if not summary.means:
        st.info("Two distinct usable frames of this size are required for an average.")
        return
    st.caption(
        "Mean raw signal per region, averaged equally across frames. "
        "Use only within this model and size group. These are frame coordinates."
    )
    with st.container(key="fv-table-intensity-" + key):
        st.table(
            [
                {
                    "Frame": name,
                    **{
                        column.capitalize(): f"{summary.means[3 * i + j]:.6g}"
                        for j, column in enumerate(_HORIZONTAL)
                    },
                }
                for i, name in enumerate(_VERTICAL)
            ]
        )
    selected = st.selectbox(
        "Trace a region", range(9), format_func=_region, index=None, key=key + "trace"
    )
    if selected is not None:
        with st.container(key="fv-table-intensity-trace-" + key):
            st.table(
                [
                    {"Input": labels[i], "Raw mean": f"{frames[i].means[selected]:.6g}"}
                    for i in summary.indices
                ]
            )
        st.caption(
            "Separate views can show the same physical item. Confirm the lighting "
            "and part position before interpreting differences."
        )


def batch_regions(report):
    groups = defaultdict(list)
    locations = {}
    for row in report.rows:
        peak = getattr(row.detail, "frame_peak", None)
        if row.status == "inspected" and peak is not None:
            groups[(peak.image_size, peak.map_size)].append((row.image_id, peak))
        elif row.status == "inspected":
            locations[row.image_id] = "No spatial result"
    if not groups and not report.count("inspected"):
        return
    with st.expander("Batch Intelligence · Peak locations"):
        st.caption(
            "Counts the highest raw response in each image, regardless of score or threshold. "
            "A peak is not a confirmed defect."
        )
        excluded = len(report.rows) - sum(map(len, groups.values()))
        if excluded:
            st.caption(f"Entries without a usable spatial result · {excluded}")
        if groups:
            st.caption("Open Frame contributions for IDs or filter Image evidence by region.")
        for index, ((size, grid), items) in enumerate(sorted(groups.items())):
            labels, frames = zip(*items, strict=True)
            image = f"{size[0]} × {size[1]} px"
            spatial = f"{grid[0]} × {grid[1]} map"
            st.markdown(f"**{image}** · {spatial}")
            summary = region_grid(list(frames), labels, index)
            _intensity(frames, labels, f"batch_region_{index}_")
            for label, vote in zip(labels, summary.votes, strict=True):
                locations[label] = f"{_location(vote)} · {image} · {spatial}"
    return locations if groups else None


def synthetic_regions():
    with st.expander("Batch Intelligence · Synthetic example"):
        st.caption(
            "Six generated patterns with known peak positions. One is flat and one repeats "
            "the first pattern. This example uses no predictions."
        )
        frames = []
        for position in ((1, 1), (2, 1), (3, 3), (10, 8), None, (1, 1)):
            pattern = np.zeros((12, 12), dtype=np.uint8)
            if position is not None:
                pattern[position] = 255
            frames.append(summarize_frame(np.repeat(pattern[:, :, None], 3, axis=2), pattern))
        labels = [f"Pattern {i + 1}" for i in range(len(frames))]
        region_grid(frames, labels, "demo")
        _intensity(frames, labels, "demo_region_")
        _registered_regions()


def _registered_regions():
    st.markdown("**Compare frame and part coordinates**")
    st.caption(
        "A separate exercise with eight generated views. Use the same two fitting pins and "
        "independent check pin as Two-view verification. Each item ID gets one attempt."
    )
    scenario = st.radio(
        "Position of the generated mark",
        ("Fixed on part", "Fixed in frame"),
        horizontal=True,
        index=None,
        key="demo_region_case",
    )
    if scenario is None:
        return
    rows = two_view_demo.region_exercise(follows_part=scenario == "Fixed on part")
    included = [r for r in rows if not r.exclusion]
    st.caption(
        f"{len(included)} of {len(rows)} views counted in both grids · "
        "Positions within 2 px of an internal grid line are excluded."
    )
    if included:
        for column, title, values in zip(
            st.columns(2),
            ("Frame", "Aligned"),
            ([r.frame for r in included], [r.aligned for r in included]),
            strict=True,
        ):
            with column:
                _grid(tuple(values.count(i) for i in range(9)), title, title + " mark locations")
                st.caption(
                    ("Camera coordinates" if title == "Frame" else "Reference plate coordinates")
                    + f" · Occupied regions {len(set(values))}"
                )
        frame_count = len({r.frame for r in included})
        aligned_count = len({r.aligned for r in included})
        if frame_count != aligned_count:
            more_compact = "plate" if aligned_count < frame_count else "camera"
            st.markdown(
                f"The same {len(included)} marks occupy fewer regions in **{more_compact} "
                "coordinates**."
            )
    with st.container(key="fv-table-aligned-items"):
        st.table(
            [
                {
                    "Item": r.item,
                    "Travel (px)": r.travel,
                    "Frame": "—" if r.exclusion else _region(r.frame),
                    "Aligned": r.exclusion or _region(r.aligned),
                }
                for r in rows
            ]
        )
    st.caption(
        "Generated IDs and exact colours only. Real batch results stay in camera coordinates. "
        "A repeated location cannot establish a defect or its cause."
    )


def _decimal(value):
    # Match the two decimals visible in the controls, including after repeated steps.
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _comparison_chart(a: Scenario, b: Scenario):
    scale = max(a.total, b.total) or Decimal(1)
    bars = []
    for label, case in (("A", a), ("B", b)):
        bars.append(
            f"<li><strong>{label} · €{case.total:,.2f}</strong>"
            f'<span aria-hidden="true"><i style="width:{case.missed_eur * 100 / scale:.4f}%"></i>'
            f'<i style="width:{case.alarms_eur * 100 / scale:.4f}%"></i></span>'
            f"Misses €{case.missed_eur:,.2f} · False alarms €{case.alarms_eur:,.2f}</li>"
        )
    st.html(
        '<ul class="fv-cost-pair" aria-label="Expected error costs per shift">'
        + "".join(bars)
        + "</ul>"
    )


def _difference(delta):
    if not delta:
        return "Equal"
    amount = "less than €0.01" if abs(delta) < Decimal("0.01") else f"€{abs(delta):,.2f}"
    return amount + (" higher" if delta > 0 else " lower")


def _sensitivity(a, b):
    if not st.toggle("Vary the defective share", key="shift_sensitivity"):
        return
    samples = sensitivity(a, b)
    affordable = [row.percent for row in samples if row.delta <= 0]
    if not affordable:
        headline = "B costs more at every defective share."
    elif all(row.delta == 0 for row in samples):
        headline = "A and B cost the same at every defective share."
    elif len(affordable) == len(samples):
        headline = "B stays within A’s cost for every defective share."
    elif len(affordable) == 1:
        headline = f"B stays within A’s cost only at {affordable[0]:.2f}% defective."
    else:
        headline = (
            f"B stays within A’s cost from {min(affordable):.2f}% to {max(affordable):.2f}% "
            "defective, inclusive."
        )
    st.markdown(f"**{headline}**")
    st.caption(
        "Only the assumed percentage of defective items changes. The table shows both "
        "extremes, your assumption and the adjacent 0.01-point steps where the result "
        "changes, if any. Costs use unrounded values before display."
    )
    with st.container(key="fv-table-cost-sensitivity"):
        st.table(
            [
                {
                    "Defective share": f"{p.percent:.2f}%"
                    + (" · current" if p.percent == a.defect_percent else ""),
                    "Shift A": f"€{p.a_eur:,.2f}",
                    "Shift B": f"€{p.b_eur:,.2f}",
                    "B vs A": _difference(p.delta),
                }
                for p in samples
            ]
        )
    st.download_button(
        "Download sensitivity JSON",
        sensitivity_json(a, b),
        file_name="hypothetical-sensitivity.json",
        mime="application/json",
        on_click="ignore",
        icon=":material/download:",
    )


def _rate_ranges(a, b):
    if not st.toggle("Stress-test the assumed rates", key="shift_ranges"):
        return
    st.caption(
        "Enter margins in percentage points. A margin of 1 moves 2% between 1% and 3%. "
        "Both shifts share the same defective percentage. Miss and false alarm rates vary "
        "independently for A and B. Ranges stop at 0% and 100%."
    )
    names = ("Defective share ±", "Miss rates ±", "False alarm rates ±")
    values = [
        _decimal(col.number_input(name, 0.0, 100.0, value, step=0.01))
        for col, name, value in zip(st.columns(3), names, (1.0, 1.0, 0.5), strict=True)
    ]
    margins = RateMargins(*values)
    span = rate_range(a, b, margins)
    st.markdown(f"**{span.conclusion}**")
    for title, pair in (("Lowest B minus A", span.minimum), ("Highest B minus A", span.maximum)):
        st.markdown(f"**{title}** · {_difference(pair.delta)}")
        st.caption(
            f"{pair.a.defect_percent:.2f}% defective · A €{pair.a.total:,.2f} "
            f"(miss {pair.a.miss_percent:.2f}%, false alarm {pair.a.alarm_percent:.2f}%) · "
            f"B €{pair.b.total:,.2f} (miss {pair.b.miss_percent:.2f}%, "
            f"false alarm {pair.b.alarm_percent:.2f}%)"
        )
    st.caption("These are possible extremes under your assumptions. No probabilities are assigned.")
    st.download_button(
        "Download rate ranges JSON",
        ranges_json(a, b, margins),
        file_name="hypothetical-rate-ranges.json",
        mime="application/json",
        on_click="ignore",
        icon=":material/download:",
    )


def _clear_review_times():
    # Explicit values also clear the still-mounted browser controls.
    st.session_state["shift_seconds_sample"] = ""
    st.session_state["shift_time_basis"] = "mean_ceil"


def _review_times():
    st.caption(
        "Use completed reviews of the same kind. Enter 2 to 100 times in whole seconds (1–3600), "
        "separated by spaces or new lines. Omit names and case codes."
    )
    text = st.text_area(
        "Seconds for each completed review",
        placeholder="Example · 18 24 31 27 45",
        key="shift_seconds_sample",
        height=80,
    )
    basis = st.radio(
        "Time to use for both scenarios",
        ("mean_ceil", "p90"),
        format_func={"mean_ceil": "Mean rounded up", "p90": "90th percentile"}.get,
        horizontal=True,
        key="shift_time_basis",
    )
    if not text:
        return None
    st.button("Clear review times", key="shift_clear_times", on_click=_clear_review_times)
    try:
        sample = ReviewTimes.parse(text)
    except ValueError:
        st.warning(
            "Check every duration. Enter 2–100 integers from 1 to 3600 without leading zeros. "
            "Use spaces or new lines, up to 1024 characters."
        )
        return None
    count, mean, tail = st.columns(3)
    count.metric("Timed reviews", str(sample.count))
    mean.metric("Mean rounded up", f"{sample.mean_ceil} s")
    tail.metric("90th percentile", f"{sample.p90} s")
    if sample.count < 10:
        st.caption("With fewer than 10 reviews, the 90th percentile is the longest time entered.")
    st.caption(
        "The mean rounds up to whole seconds. "
        "At least 90% of the entered reviews finished within the 90th percentile time. "
        "The download includes the count, rounded mean and 90th percentile. "
        "It omits the full list. Small samples can reveal individual times. "
        "Switching off timed reviews clears the sample."
    )
    return sample, basis


def _review_capacity(a: Scenario, b: Scenario):
    if not st.toggle("Check review capacity", key="shift_review_capacity"):
        return
    st.caption(
        "Each flagged item gets one review. Use the baseline rates above and allow the "
        "same time per person. Only complete reviews count toward capacity."
    )
    timed = st.toggle("Use timed reviews", key="shift_timed_reviews")
    people, minutes, seconds = st.columns(3)
    reviewers = people.number_input("Reviewers", 1, 100, 1)
    available = minutes.number_input("Minutes per reviewer", 0, 1440, 15)
    duration = seconds.number_input(
        "Manual estimate (seconds)" if timed else "Seconds per alert",
        1,
        3600,
        30,
        key="fv_field_Seconds per alert",
        disabled=timed,
    )
    timing = None
    if timed:
        timing = _review_times()
        if timing is None:
            return
        sample, basis = timing
        duration = sample.seconds(basis)
    plan = ReviewPlan(reviewers, available, duration)
    first, second = plan.demand(a), plan.demand(b)
    over = [label for label, d in (("A", first), ("B", second)) if d.above_capacity > 0]
    if len(over) == 2:
        message = "Both scenarios exceed capacity."
    elif over:
        message = f"Only {over[0]} exceeds capacity."
    else:
        message = "Both scenarios fit."
    st.markdown(f"**{plan.capacity:,} reviews per shift · {message}**")
    scale = max(plan.capacity, first.alerts, second.alerts, 1)
    marker = plan.capacity * Decimal(100) / scale
    bars = []
    for label, demand in (("A", first), ("B", second)):
        gap = demand.above_capacity
        balance = "at capacity"
        if gap:
            side = "above" if gap > 0 else "below"
            balance = f"{abs(gap).normalize():,f} {side} capacity"
        bars.append(
            f"<li><strong>{label} · {demand.alerts.normalize():,f} alerts · {balance}</strong>"
            f'<span aria-hidden="true" style="--review-limit:{marker:.6f}%">'
            f'<i style="width:{demand.flagged_defects * 100 / scale:.6f}%"></i>'
            f'<i style="width:{demand.false_alarms * 100 / scale:.6f}%"></i></span>'
            f"Flagged defects {demand.flagged_defects.normalize():,f} · "
            f"False alarms {demand.false_alarms.normalize():,f} · "
            f"Time needed per reviewer {demand.minutes_each_needed:,} min</li>"
        )
    st.html(
        '<ul class="fv-cost-pair fv-review-demand" aria-label="Average alerts per shift">'
        + "".join(bars)
        + "</ul>"
    )
    st.caption(
        "The vertical line marks capacity. Bars show flagged defects followed by false alarms. "
        "Time rounds up to whole minutes per person to cover average demand. Individual shifts "
        "can vary. This comparison adds no labour costs and does not predict queue lengths."
    )
    st.download_button(
        "Download timed capacity JSON" if timed else "Download review capacity JSON",
        review_capacity_json(a, b, plan, timing=timing),
        file_name="hypothetical-timed-capacity.json"
        if timed
        else "hypothetical-review-capacity.json",
        mime="application/json",
        on_click="ignore",
        icon=":material/download:",
    )


def _compare_costs(a: Scenario):
    st.caption(
        "Scenario A uses the rates above. Change only the two error rates for B. "
        "Both scenarios use the same shift volume, defect percentage and unit costs."
    )
    left, right = st.columns(2)
    miss = left.number_input("B · Miss rate among defective items (%)", 0.0, 100.0, 5.0, step=0.01)
    alarm = right.number_input(
        "B · False alarm rate among good items (%)", 0.0, 100.0, 2.0, step=0.01
    )
    b = a.alternative(miss_percent=_decimal(miss), alarm_percent=_decimal(alarm))
    delta = b.total - a.total
    if not delta:
        headline = "Equal expected error cost per shift"
    else:
        headline = f"B · {_difference(delta)} per shift"
    st.markdown(f"**{headline}**")
    _comparison_chart(a, b)
    st.caption(
        f"B averages {b.missed:,.2f} misses and {b.false_alarms:,.2f} false alarms. "
        "Bars show misses first, then false alarms on a shared scale. "
        "Differences use unrounded amounts."
    )
    limit = b.max_alarm_percent(a.total)
    if limit is None:
        message = "Misses alone in B exceed A’s total, even at zero false alarms."
    elif limit == 100:
        message = "Every false alarm rate from 0% to 100% keeps B within A’s total."
    else:
        message = (
            f"At B’s miss rate, a false alarm rate of at most **{limit:.2f}%** among good "
            "items keeps B within A’s total (0.01 percentage point steps)."
        )
    st.markdown(message)
    st.download_button(
        "Download hypothetical comparison",
        comparison_json(a, b),
        file_name="hypothetical-shift.json",
        mime="application/json",
        on_click="ignore",
        icon=":material/download:",
    )
    _sensitivity(a, b)
    _rate_ranges(a, b)
    _review_capacity(a, b)


def cost_simulator():
    with st.expander("Cost simulator · Hypothetical shift", key="fv_cost_simulator"):
        st.caption(
            "Edit these example assumptions. This calculation is independent of inspections, "
            "reviews and research exports. Inputs use two decimal places."
        )
        volume_col, defect_col = st.columns(2)
        volume = volume_col.number_input("Items per shift", 1, 10_000_000, 1000)
        defect = defect_col.number_input("Defective items (%)", 0.0, 100.0, 2.0, step=0.1)
        missed_col, alarm_col = st.columns(2)
        miss = missed_col.number_input(
            "Miss rate among defective items (%)", 0.0, 100.0, 10.0, step=0.1
        )
        alarm = alarm_col.number_input(
            "False alarm rate among good items (%)", 0.0, 100.0, 1.0, step=0.1
        )
        miss_cost = missed_col.number_input("Cost per missed defect (€)", 0.0, 1_000_000.0, 50.0)
        alarm_cost = alarm_col.number_input("Cost per false alarm (€)", 0.0, 1_000_000.0, 2.0)
        try:
            scenario = Scenario(
                volume, *(_decimal(n) for n in (defect, miss, alarm, miss_cost, alarm_cost))
            )
        except ValueError as exc:
            st.error(str(exc))
            return
        st.markdown(f"**Expected error cost per shift · €{scenario.total:,.2f}**")
        st.markdown(
            "| Outcome | Expected count | Cost |\n"
            "|---|---:|---:|\n"
            f"| Missed defects | {scenario.missed:,.2f} | "
            f"€{scenario.missed_eur:,.2f} |\n"
            f"| False alarms | {scenario.false_alarms:,.2f} | "
            f"€{scenario.alarms_eur:,.2f} |"
        )
        st.caption(
            "Counts are averages over repeated shifts. A one percentage point change in the "
            f"miss rate is worth €{scenario.defective * scenario.miss_cost / 100:,.2f} per shift. "
            "For false alarms the equivalent is "
            f"€{(scenario.volume - scenario.defective) * scenario.alarm_cost / 100:,.2f}."
        )
        if st.checkbox("Compare with a second scenario"):
            _compare_costs(scenario)
