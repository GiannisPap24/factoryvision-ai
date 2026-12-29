"""Independent accounting fixtures for fv-study-v1. No user library or labels."""

from dataclasses import replace

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_pattern_demo import opened
from test_review_app import button
from test_visual_memory_ui import control
from test_visual_retrieval import A, B, Q, rectangle

from factoryvision import retrieval_study
from factoryvision.app import study_ui
from factoryvision.inference import retrieval_evaluation as ev
from factoryvision.inference import visual_retrieval as vr
from factoryvision.inference import visual_store as store


def measure(report):
    return {m.name: (m.count, m.total) for m in report.measures}


def sample():
    a = ev.Item(A, 1, True, rectangle(18))
    b = ev.Item(B, 2, True, rectangle(23))
    q = ev.Item(Q, 3, True, rectangle())
    return (a, b), (q,), {"q": "bar", "a": "bar", "b": "dot"}


def test_truth_affects_accounting_only(monkeypatch):
    gallery, queries, labels = sample()
    calls = []
    real = vr.search

    def watch(*args, **kw):
        calls.append((args, kw))
        return real(*args, **kw)

    monkeypatch.setattr(vr, "search", watch)
    success = ev.evaluate(gallery, queries, labels)
    assert measure(success)["Clear first hit"] == (1, 1)
    assert measure(success)["False return"] == (0, 0)
    assert study_ui._rate(success.measures[-1]) == "Unavailable"
    second = ev.evaluate(gallery, queries, {**labels, "q": "dot"})
    assert measure(second)["Wrong clear leader"] == (1, 1)
    assert measure(second)["Hit within three"] == (1, 1)
    assert second.outcomes[0].first_relevant == 2
    absent = ev.evaluate(gallery, queries, {**labels, "q": "ring"})
    assert measure(absent)["False clear leader"] == (1, 1)
    assert measure(absent)["False return"] == (1, 1)
    assert measure(absent)["Hit within three"] == (0, 0)
    assert calls[0] == calls[1] == calls[2]


def test_ties_and_nonreturns_stay_in_denominators():
    (a, b), (q,), labels = sample()
    tie = ev.evaluate([a, replace(b, grid=rectangle(16))], [q], labels)
    assert measure(tie)["Ambiguity"] == (1, 1)
    assert measure(tie)["Clear first hit"] == (0, 1)
    assert measure(tie)["Hit within three"] == (1, 1)
    for probe in (
        replace(q, registered=False),
        replace(q, grid=bytes(4096)),
        replace(q, grid=rectangle(x=24, y=38)),
    ):
        r = ev.evaluate([a, b], [probe], labels)
        assert measure(r)["Coverage"] == (0, 1)
        assert measure(r)["Hit within three"] == (0, 1)
        assert measure(r)["Wrong clear leader"] == (0, 1)
    result = ev.evaluate([replace(a, registered=False), b], [q], labels)
    assert measure(result)["Wrong clear leader"] == (1, 1)


@pytest.mark.parametrize(
    "changes",
    [
        {"profile": replace(Q, part=A.part)},
        {"profile": replace(Q, inspection=A.inspection)},
        {"profile": replace(Q, setup=None)},
        {"profile": replace(Q, saved=A.saved)},
        {"profile": replace(Q, artifact="other")},
        {"profile": replace(Q, key=A.key)},
        {"capture_group": 1},
        {"capture_group": True},
        {"capture_group": 0},
        {"grid": rectangle(18)},
        {"registered": 1},
        {"grid": bytes(100)},
    ],
)
def test_abort_invalid_partition_before_search(changes, monkeypatch):
    gallery, (q,), labels = sample()
    monkeypatch.setattr(vr, "search", lambda *_args, **_kwargs: pytest.fail("search called"))
    with pytest.raises(ValueError):
        ev.evaluate(gallery, [replace(q, **changes)], labels)


def test_require_resolved_classes_and_frozen_version(monkeypatch):
    gallery, queries, labels = sample()
    for truth in ({}, {**labels, "b": None}, {**labels, "b": " "}, {**labels, "extra": "x"}):
        with pytest.raises(ValueError, match="resolved"):
            ev.evaluate(gallery, queries, truth)
    with pytest.raises(ValueError, match="partitions"):
        ev.evaluate(gallery, [], labels)
    monkeypatch.setattr(vr, "VERSION", "changed")
    with pytest.raises(ValueError, match="frozen"):
        ev.evaluate(gallery, queries, labels)


def test_fixed_study_with_hard_negatives_and_difficult_queries():
    gallery, queries, labels = retrieval_study.partitions()
    assert len(gallery) == 8 and len(queries) == 18 and len(labels) == 26
    result = retrieval_study.run()
    assert result == ev.evaluate(reversed(gallery), queries, labels)
    assert measure(result) == {
        "Clear first hit": (4, 14),
        "Hit within three": (10, 14),
        "Coverage": (16, 18),
        "Ambiguity": (11, 18),
        "Wrong clear leader": (1, 14),
        "False return": (4, 4),
        "False clear leader": (0, 4),
    }
    assert result.outcomes[5].first_relevant == 4
    assert [r.query for r in result.outcomes if not r.returned] == ["Q13", "Q14"]


def test_study_and_retrieval_can_coexist_without_saving(source_app):
    at, engine = opened(source_app)
    at.radio("demo_memory_retrieval").set_value("Earlier maps").run()
    previous = at.session_state["synthetic_demo"]
    assert not at.toggle("demo_memory_study").value
    at.toggle("demo_memory_study").set_value(True).run()
    assert not at.exception and len(at.selectbox("demo_memory_study_item").options) == 18
    at.selectbox("demo_memory_study_item").set_value("Q06").run()
    assert not at.exception and len(at.image) == 14
    assert any("First relevant position 4" in t.value for t in at.caption)
    at.selectbox("demo_memory_study_item").set_value("Q15").run()
    choices = control(at, "selectbox", "Gallery example")
    assert choices.value is None and len(at.image) == 11
    choices.set_value(choices.options[0].split()[0]).run()
    assert len(at.image) == 14
    at.selectbox("demo_memory_study_item").set_value("Q13").run()
    assert not at.exception and len(at.image) == 11
    assert not any(w.label == "Gallery example" for w in at.selectbox)
    assert at.session_state["synthetic_demo"] is previous
    assert not (engine.root / store.FILE).exists()
    button(at, "Generate synthetic demo").click().run()
    assert not at.toggle("demo_memory_study").value
    assert "demo_memory_study_item" not in at.session_state
