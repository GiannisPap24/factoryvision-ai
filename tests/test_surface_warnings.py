"""Synthetic ordered item windows for exploratory human review."""

from dataclasses import replace

import pytest
from test_surface_analytics import DAY, SCOPE, triple
from test_traceability import ITEM

from factoryvision.inference import manual_store as store
from factoryvision.inference import surface_analytics as stats
from factoryvision.inference import surface_warnings as warnings

X = stats.Mark(1, "C3", "Scratch", "Major", None)
OTHER = replace(X, cell="D3")
DENT = replace(X, defect="Dent")
MATCH = replace(X, verdict=stats.MATCH)
DIFF = replace(X, verdict="Location differs")
UNKNOWN = replace(X, verdict="Cannot verify location")
STAMP = 1_767_571_200_000_000


def rows(spec, lot="A"):
    """Oldest first. A blank is mapped with a disputed trace, outside the numerator."""
    return tuple(
        stats.Row(
            f"{lot}-{i}", str(i), STAMP + i * DAY, lot, False, False, (X if c == "x" else DIFF,)
        )
        for i, c in enumerate(spec)
    )


def evaluate(entries, filters=stats.ALL, lots=(), scope=SCOPE):
    sample = stats.Sample(len(entries), 0, {scope: tuple(entries)})
    token, _ = stats.selection(sample, scope, lots)
    return warnings.evaluate(sample, scope, filters, lots, aligned_selection=token)


@pytest.mark.parametrize(
    "sequence,active,rising,previous",
    [
        ("xxx", False, False, None),
        ("xxxx", False, False, None),
        ("--xx-", False, False, None),
        ("xx-x-", True, False, None),
        ("--xx-xxx--", True, False, 2),
        ("---x-xxx--", True, True, 1),
        ("-----xx---", False, False, None),
        ("xxxxx-----", False, False, None),
        ("xxxxx--x--xxxxx", True, True, 1),
        ("-----xxxxx", True, True, 0),
    ],
)
def test_inclusive_limits_without_backfilling(sequence, active, rising, previous):
    entries = rows(sequence)
    result = evaluate(entries[::-1])
    assert result.coverage[0].windows == min(2, len(sequence) // 5)
    assert bool(result.warnings) == active
    if active:
        (signal,) = result.warnings
        assert signal.cluster and signal.rising is rising and not signal.peers
        assert signal.recent.start == entries[-5].day and signal.recent.end == entries[-1].day
        assert signal.recent.items == sequence[-5:].count("x")
        assert (signal.previous.items if signal.previous else None) == previous


def test_repeated_lines_and_review_evidence():
    entries = list(rows("xx---"))
    extra = replace(X, number=2, level="Minor")
    entries[1] = replace(entries[1], marks=(MATCH, extra))
    entries[2] = replace(entries[2], marks=(DIFF, replace(UNKNOWN, number=2)))
    assert not evaluate(entries).warnings
    entries[3] = replace(entries[3], marks=(MATCH,))
    (signal,) = evaluate(entries).warnings
    assert (signal.recent.items, signal.recent.reviewed, len(signal.recent.lines)) == (3, 2, 4)
    assert not evaluate(entries, stats.Filters(matches_only=True)).warnings
    assert not evaluate(entries, stats.Filters("Dent")).warnings
    assert not evaluate(entries, stats.Filters(level="Minor")).warnings
    assert evaluate(entries, stats.Filters("Scratch", "Major")).warnings[0].recent.items == 3


def test_no_mixing_cells_types_or_excluded_inspections():
    entries = list(rows("xx---"))
    entries[2] = replace(entries[2], marks=(DENT,))
    entries[3] = replace(entries[3], marks=(OTHER,))
    assert not evaluate(entries).warnings
    entries[4] = replace(entries[4], marks=(X,))
    for flags in (dict(repeat=True), dict(unresolved=True), dict(marks=())):
        bad = replace(entries[4], key="ignored", saved=STAMP + 9 * DAY, **flags)
        result = evaluate([*entries, bad])
        assert result.coverage[0].mapped == 5 and result.warnings[0].recent.items == 3


def test_shared_pattern_per_lot_and_narrow_selection():
    a, b = rows("xx---"), rows("---xx", "B")
    entries = (*a, *b, *rows("xxxx", "C"), *rows("x----", "D"))
    assert not evaluate(entries, lots=("A",)).warnings
    assert not evaluate(entries, lots=("B", "D")).warnings
    assert evaluate(entries).warnings == evaluate(entries, lots=("B", "A")).warnings
    one, two = evaluate(entries).warnings
    assert (one.lot, one.peers, two.lot, two.peers) == ("A", ("B",), "B", ("A",))
    assert not one.cluster and not two.rising
    for other in (DENT, OTHER):
        different = [replace(r, marks=(other,)) if X in r.marks else r for r in b]
        assert not evaluate((*a, *different)).warnings


def test_overlapping_rules_are_merged_and_rising_is_first():
    results = evaluate((*rows("xxxxx"), *rows("-----xxx--", "B"), *rows("xx---", "C")))
    b, a, c = results.warnings
    assert b.lot == "B" and b.rising and b.cluster and b.peers == ("A", "C")
    assert a.lot == "A" and a.cluster and not a.rising
    assert c.lot == "C" and not c.cluster and c.peers == ("A", "B")


@pytest.mark.parametrize("index,windows,tied", [(0, 1, True), (5, 0, True), (8, 2, False)])
def test_cutoff_ties_cannot_be_broken_by_key(index, windows, tied):
    entries = list(rows("------xxxxx"))
    entries[index] = replace(entries[index], saved=entries[index + 1].saved)
    result = evaluate(entries)
    assert result.coverage[0].windows == windows and result.coverage[0].tied is tied
    assert len(result.warnings) == int(windows > 0)
    if windows:
        assert result.warnings[0].rising is (windows == 2)


def test_alignment_codes_and_live_versions_required():
    a, b = rows("xxxxx"), rows("xxxxx", "B")
    entries = a + b
    sample = stats.Sample(10, 0, {SCOPE: entries})
    assert warnings.evaluate(sample, SCOPE) is None
    token, _ = stats.selection(sample, SCOPE)
    assert warnings.evaluate(sample, SCOPE, lots=("A",), aligned_selection=token) is None
    for changes in (dict(version="new"), dict(repeat=True)):
        altered = replace(sample, groups={SCOPE: (replace(a[0], **changes), *entries[1:])})
        assert warnings.evaluate(altered, SCOPE, aligned_selection=token) is None
    assert evaluate([replace(r, lot=None) for r in a], scope=stats.Scope(SCOPE.setup)) is None
    with pytest.raises(ValueError):
        warnings.evaluate(sample, SCOPE, filters=None)
    with pytest.raises(ValueError):
        warnings.evaluate(sample, SCOPE, lots=("missing",))


def test_real_store_retention_and_repeat_identity(tmp_path, monkeypatch):
    begin = store._now()
    for i in range(6):
        monkeypatch.setattr(store, "_now", lambda i=i: begin + i * DAY)
        triple(tmp_path, replace(ITEM, serial=str(i % 5)))

    def read():
        sample = stats.read(tmp_path)
        token, _ = stats.selection(sample, SCOPE)
        return warnings.evaluate(sample, SCOPE, aligned_selection=token)

    report = read()
    assert report.coverage[0].mapped == 5
    assert [(w.cell, w.recent.items) for w in report.warnings] == [("C3", 5), ("E1", 5)]
    monkeypatch.setattr(store, "_now", lambda: begin + store.PHOTO)
    report = read()
    assert report.coverage[0].mapped == 4 and not report.warnings


@pytest.mark.parametrize("prior_pending,rising", [(0, True), (1, True), (2, False), (5, False)])
def test_prior_pending_reviews_cannot_fake_a_rise(prior_pending, rising):
    entries = list(rows("----------"))
    for i in range(prior_pending):
        entries[i] = replace(entries[i], marks=(X, replace(X, number=2)))
    for i in (5, 6, 7):
        entries[i] = replace(entries[i], marks=(MATCH, replace(X, number=2)))
    (signal,) = evaluate(entries, stats.Filters(matches_only=True)).warnings
    assert signal.previous.items == 0 and signal.previous.pending == prior_pending
    assert signal.recent.items == 3 and signal.recent.pending == 0
    assert len(signal.previous.rows) == 5
    assert signal.increase and signal.rising is rising


def test_tied_earliest_capture_is_not_decided_by_random_key(tmp_path, monkeypatch):
    stamp = store._now()
    monkeypatch.setattr(store, "_now", lambda: stamp)
    for i in range(5):
        triple(tmp_path, replace(ITEM, serial=str(i)))
    triple(tmp_path, replace(ITEM, serial="0"))
    sample = stats.read(tmp_path)
    token, _ = stats.selection(sample, SCOPE)
    report = warnings.evaluate(sample, SCOPE, aligned_selection=token)
    assert report.coverage[0].mapped == 4 and not report.warnings
    (summary,) = stats.analyze(sample, SCOPE, aligned_selection=token)
    assert (summary.mapped, summary.ambiguous, summary.repeats) == (4, 1, 1)
