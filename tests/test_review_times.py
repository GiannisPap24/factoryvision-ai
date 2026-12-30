"""Anonymous, operator-entered times for the two hypothetical review scenarios."""

import json

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_shift_comparison import A, alternative, compare, put, shown

from factoryvision.domain.cost_scenario import ReviewPlan, ReviewTimes, review_capacity_json


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "15",
        "0 1",
        "9 -1",
        "1 3601",
        "12,5 30",
        "1 2.5",
        "1e2 2",
        "03 04",
        "1 19 Name",
        "1 2\x00",
        "１ 2",
        "1 " * 101,
        "1 2" + " " * 1022,
        None,
        2,
        True,
    ],
)
def test_incomplete_or_invalid_sample_is_never_partially_accepted(text):
    with pytest.raises(ValueError, match="Check the review times"):
        ReviewTimes.parse(text)


def test_nearest_rank_and_whole_second_mean_do_not_round_down():
    assert ReviewTimes.parse("  1 \t3600\r\n") == ReviewTimes(2, 1801, 3600)
    assert ReviewTimes.parse("1 1 1 1 1 1 1 1 100 1") == ReviewTimes(10, 11, 1)
    assert ReviewTimes.parse("3600 " * 100) == ReviewTimes(100, 3600, 3600)
    for n in range(2, 101):
        values = list(range(n, 0, -1))
        times = ReviewTimes.parse("\n".join(map(str, values)))
        assert (times.mean_ceil - 1) * n < sum(values) <= times.mean_ceil * n
        assert (times.p90 - 1) * 10 < 9 * n <= times.p90 * 10
    for args in [(1, 10, 10), (2, 0, 10), (10, 1, True)]:
        with pytest.raises(ValueError):
            ReviewTimes(*args)


def test_export_preserves_original_contract_and_contains_no_individual_times():
    sample = ReviewTimes.parse("13 18 42 23")
    plan = ReviewPlan(2, 15, 24)
    baseline = json.loads(review_capacity_json(A, alternative(), plan))
    assert "timing" not in baseline and baseline["schema"] == "hypothetical-review-capacity-v1"
    result = json.loads(review_capacity_json(A, alternative(), plan, timing=(sample, "mean_ceil")))
    assert result.pop("schema") == "hypothetical-timed-review-capacity-v1"
    assert result.pop("timing") == {
        "source": "user_entered",
        "completed": 4,
        "mean_seconds_rounded_up": 24,
        "p90_seconds_nearest_rank": 42,
        "basis": "mean_ceil",
    }
    baseline.pop("schema")
    assert result == baseline
    worse = ReviewPlan(2, 15, sample.seconds("p90"))
    tail = json.loads(review_capacity_json(A, alternative(), worse, timing=(sample, "p90")))
    assert tail["capacity_per_shift"] == 42 and tail["timing"]["basis"] == "p90"
    for basis in ("p90", "other"):
        with pytest.raises(ValueError):
            review_capacity_json(A, alternative(), plan, timing=(sample, basis))


def test_timed_capacity_across_language_invalid_input_and_clear(source_app):
    at, engine = source_app
    at.run().selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Statistics").run()
    compare(at).check().run()
    at.toggle("shift_review_capacity").set_value(True).run()
    put(at, "Seconds per alert", 45)
    at.toggle("shift_timed_reviews").set_value(True).run()
    assert at.number_input("fv_field_Seconds per alert").disabled
    assert len(at.get("download_button")) == 1
    key = "shift_seconds_sample"
    at.text_area(key).set_value("18 24 31 27 45").run()
    shown(at, "31 reviews per shift")
    assert at.get("download_button")[-1].label == "Download timed capacity JSON"
    at.radio("shift_time_basis").set_value("p90").run()
    shown(at, "20 reviews per shift")
    switch(at, "el")
    assert at.text_area(key).value == "18 24 31 27 45"
    assert at.radio("shift_time_basis").value == "p90"
    shown(at, "20 αξιολογήσεις ανά βάρδια")
    assert "90ό εκατοστημόριο" in at.radio("shift_time_basis").options
    at.radio("shift_time_basis").set_value("mean_ceil").run()
    shown(at, "31 αξιολογήσεις ανά βάρδια · Μόνο το B υπερβαίνει τη δυναμικότητα.")
    chart = next(
        x.proto.body
        for x in at.get("html")
        if x.proto.body.startswith('<ul class="fv-cost-pair fv-review-demand"')
    )
    assert "27,8 ειδοποιήσεις · 3,2 κάτω από το όριο" in chart
    assert "Ψευδείς συναγερμοί 9,8" in chart and "Χρόνος ανά αξιολογητή 14 λεπτά" in chart
    at.radio("shift_time_basis").set_value("p90").run()
    switch(at, "en")
    at.text_area(key).set_value("18 25.5").run()
    assert any("Check every duration" in w.value for w in at.warning)
    assert len(at.get("download_button")) == 1
    assert not any("reviews per shift" in m.value for m in at.markdown)
    at.text_area(key).set_value("18 24 31 27 45").run()
    assert at.radio("shift_time_basis").value == "p90"
    shown(at, "20 reviews per shift")
    at.button("shift_clear_times").click().run()
    assert not at.text_area(key).value
    at.text_area(key).set_value("10 20").run()
    assert at.radio("shift_time_basis").value == "mean_ceil"
    at.toggle("shift_timed_reviews").set_value(False).run()
    assert key not in at.session_state and "shift_time_basis" not in at.session_state
    assert at.number_input("fv_field_Seconds per alert").value == 45
    shown(at, "20 reviews per shift")
    at.toggle("shift_timed_reviews").set_value(True).run()
    at.text_area(key).set_value("11 19").run()
    at.radio("fv_reports_area").set_value("Daily work").run()
    assert key not in at.session_state and "shift_time_basis" not in at.session_state
    assert not at.exception and not (engine.root / ".factoryvision").exists()
