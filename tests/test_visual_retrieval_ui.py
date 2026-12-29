"""Source-only UI checks with fabricated snapshots in a temporary private store."""

from fractions import Fraction

from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_memory_ui import toggle
from test_pattern_demo import opened
from test_review_app import button
from test_visual_memory_ui import consent, control, reports
from test_visual_retrieval import rectangle, seed
from test_visual_store import clock as clock

from factoryvision.app import retrieval_ui
from factoryvision.inference import visual_store as store


def test_display_does_not_round_positive_or_partial_overlaps_to_endpoints():
    assert retrieval_ui._percentage(Fraction(1, 10000)) == "under 0.1%"
    assert retrieval_ui._percentage(Fraction(9999, 10000)) == "over 99.9%"
    assert retrieval_ui._percentage(Fraction(1)) == "100.0%"


def choices(at):
    return control(at, "multiselect", "Earlier cases to compare")


def pick(at):
    return control(at, "selectbox", "Compare earlier map")


def search(at):
    toggle(at, "Find earlier maps").set_value(True).run()
    assert not at.exception


def test_comparison_requires_exact_selection_and_never_opens_photos(source_app, clock, monkeypatch):
    at, engine = source_app
    a = seed(engine.root, 2, rectangle(18))
    clock(1)
    b = seed(engine.root, 3, rectangle(20))
    clock(2)
    seed(engine.root, 4, rectangle(19), setup=9)
    clock(3)
    q = seed(engine.root, 1, rectangle())
    state = store.inventory(engine.root)
    seen = []
    real = store.load_grids

    def read(root, token, keys):
        seen.append(keys)
        return real(root, token, keys)

    def forbid(*args):
        raise AssertionError("Retrieval must not read a photo")

    monkeypatch.setattr(store, "load", forbid)
    monkeypatch.setattr(store, "load_grids", read)
    at.run()
    reports(at)
    search(at)
    assert len(choices(at).options) == 2
    choices(at).set_value([b]).run()
    assert not seen and not consent(at, "I verified").value
    consent(at, "I verified").check().run()
    assert not at.exception and seen == [[q, b]] and pick(at).value == b
    explanation = next(item.value for item in at.caption if "Observations do not" in item.value)
    assert (
        "NEEDS_FURTHER_REVIEW" not in explanation and explanation.count("Needs further review") == 1
    )
    assert len(at.image) == 3
    choices(at).set_value([a, b]).run()
    assert not consent(at, "I verified").value and not at.image and len(seen) == 1
    consent(at, "I verified").check().run()
    assert pick(at).value == a and len(pick(at).options) == 2
    pick(at).set_value(b).run()
    assert len(at.image) == 3 and pick(at).value == b
    assert any("66.7%" in m.value for m in at.markdown)
    assert store.inventory(engine.root) == state
    clock(34)
    button(at, "Refresh visual memory").click().run()
    assert not at.image and not toggle(at, "Find earlier maps").value
    search(at)
    choices(at).set_value([a]).run()
    consent(at, "I verified").check().run()
    assert pick(at).value == a and len(at.image) == 3
    control(at, "selectbox", "Visual case").set_value(a).run()
    assert not toggle(at, "Find earlier maps").value
    search(at)
    assert not at.exception and not at.image
    assert any("No compatible earlier" in item.value for item in at.info)


def test_no_false_results_when_maps_duplicate_or_removed(source_app, clock):
    at, engine = source_app
    a = seed(engine.root, 2, rectangle())
    clock(1)
    seed(engine.root, 1, rectangle())
    at.run()
    reports(at)
    search(at)
    choices(at).set_value([a]).run()
    consent(at, "I verified").check().run()
    assert not at.image and any("Identical grid" in item.value for item in at.caption)
    assert any("No earlier part" in item.value for item in at.info)
    store.remove(engine.root, store.inventory(engine.root).token, a, confirmed=True)
    at.run()
    assert not at.exception and not toggle(at, "Find earlier maps").value


def test_demo_alternatives_no_automatic_winner_or_persistence(source_app):
    at, engine = opened(source_app)
    saved = at.session_state["synthetic_demo"]
    for scenario in ("Earlier maps", "Close alternatives", "Weak signal", "Unknown pose"):
        at.radio("demo_memory_retrieval").set_value(scenario).run()
        assert not at.exception
        if scenario == "Earlier maps":
            assert pick(at).value == "A" and len(at.image) == 11
        elif scenario == "Close alternatives":
            assert pick(at).value is None and len(at.image) == 8
            assert any("No clear winner" in w.value for w in at.warning)
            pick(at).set_value("B").run()
            assert len(at.image) == 11 and not at.exception
        else:
            assert len(at.image) == 8 and not any(
                s.label == "Compare earlier map" for s in at.selectbox
            )
        assert at.session_state["synthetic_demo"] is saved
    assert not (engine.root / store.FILE).exists()
    button(at, "Reports").click().run()
    assert "demo_memory_retrieval" not in at.session_state
