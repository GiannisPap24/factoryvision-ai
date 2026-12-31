"""Exercise the actual PDF canvas, retention boundaries and live station roles."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import partial

import pytest
from test_inspection_access import station as station
from test_manual_inspection import add
from test_metal_surface import BASE, CLEAR, UNKNOWN
from test_surface_analytics import triple
from test_surface_annotation import annotated
from test_surface_map import DENT, EXTRA, MINOR, SCALE, Annotation, mapped
from test_traceability import ITEM

from factoryvision.app import surface_report as report
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal
from factoryvision.inference import reinspection, surface_measurement
from factoryvision.inference.surface_annotation import VERDICTS


def download(root, case, greek=False):
    return store.surface_download(root, case.key, case.version, partial(report.render, greek=greek))


@pytest.fixture
def drawn(monkeypatch):
    # Capture the text actually printed, including compressed Unicode PDF strings.
    strings = []
    draw = report.Canvas.drawString

    def capture(pdf, x, y, value):
        assert x >= 32 and 30 <= y <= report.A4[1] - 30
        assert pdf.stringWidth(value) + x <= report.A4[0] - 32
        strings.append(value)
        return draw(pdf, x, y, value)

    monkeypatch.setattr(report.Canvas, "drawString", capture)
    return strings


@pytest.mark.parametrize("greek", [False, True])
def test_maximum_map_and_privacy(tmp_path, drawn, greek, monkeypatch):
    last = replace(EXTRA, line=Annotation(((0, 12), (110, 70)), scale=SCALE, grade=MINOR))
    other = replace(EXTRA, line=Annotation(((10, 3), (121, 16)), scale=SCALE, grade=MINOR))
    production = replace(ITEM, serial="SYNTH-00012")
    mapped(tmp_path, production=production, additional=(EXTRA, DENT, other, last))
    (case,) = store.cases(tmp_path)
    for name in ("_pixels", "load_map", "load_after", "load_crop"):
        monkeypatch.setattr(store, name, lambda *a: pytest.fail("No picture export"))
    raw = download(tmp_path, case, greek)()
    assert raw.startswith(b"%PDF-") and raw.rstrip().endswith(b"%%EOF")
    assert b"/Count 2" in raw and b"/FontFile2" in raw and b"/Subtype /Image" not in raw
    assert drawn.count(report.reference(case)) == 4
    assert drawn.count("ΠΡΟΣΧΕΔΙΟ  /  ΑΝΥΠΟΓΡΑΦΟ" if greek else "DRAFT  /  UNSIGNED") == 2
    assert (
        "Το προσχέδιο δεν καταγράφει απόφαση για το τεμάχιο."
        if greek
        else "This draft contains no product decision."
    ) in drawn
    assert ("Αναφορά ποιότητας" if greek else "Quality report") in drawn
    assert ("Δελτίο επιθεώρησης" if greek else "Inspection record") in drawn
    assert ("Υπογραφή" if greek else "Signature") in drawn
    assert ("541,13 px" if greek else "541.13 px") in drawn
    assert ("75,051 mm" if greek else "75.051 mm") in drawn
    assert ("2,403 mm" if greek else "2.403 mm") in drawn
    assert ("Στο όριο" if greek else "At edge") in drawn
    assert ("X 51,1%   Y 47,4%" if greek else "X 51.1%   Y 47.4%") in drawn
    assert ("Μεγάλη" if greek else "Major") in drawn
    for secret in (
        case.key,
        case.version,
        ITEM.product,
        ITEM.lot,
        production.serial,
        ITEM.line,
        ITEM.view,
        str(tmp_path),
    ):
        assert secret not in " ".join(drawn) and secret.encode() not in raw
    assert store.cases(tmp_path) == (case,)


def test_no_scale_no_implied_unit_and_tiny_physical_length(tmp_path, drawn):
    annotated(tmp_path)
    (case,) = store.cases(tmp_path)
    assert download(tmp_path, case)()
    assert "No verified scale" in drawn
    assert not any(v.endswith(" mm") for v in drawn)
    line = replace(
        case.annotation,
        points=((0, 1), (1, 1)),
        scale=surface_measurement.Scale(800, 1, 100, 1, True),
    )
    annotated(tmp_path, annotation=line)
    assert download(tmp_path, store.cases(tmp_path)[0], True)()
    assert "<0,001 mm" in drawn


@pytest.mark.parametrize("greek", [False, True])
def test_no_line_quality_limits_and_long_labels(tmp_path, drawn, greek):
    add(
        tmp_path,
        product="MetalParts",
        surface=metal.Assessment(BASE, metal.NEGATIVE),
        observation=CLEAR,
    )
    (case,) = store.cases(tmp_path)
    assert download(tmp_path, case, greek)()
    assert ("Χωρίς επιβεβαιωμένη κλίμακα" if greek else "No verified scale") in drawn
    # Exercise the bounded vocabulary independently of which flags can co-occur.
    repair = reinspection.Report(
        case.saved, "reviewer-secret", "Component replacement", "Improved, still visible", ITEM
    )
    changed = replace(
        case,
        surface=metal.Assessment(BASE, metal.UNABLE, metal.ISSUES),
        first=UNKNOWN,
        repair=repair,
        author="author-secret",
    )
    assert report.render(changed, greek=greek)
    for key in (*metal.ISSUES, metal.UNABLE, repair.action, repair.conclusion):
        assert any((report.GREEK[key] if greek else key) in v for v in drawn)
    assert "secret" not in "".join(drawn)


@pytest.mark.parametrize("change", ["deleted", "expired", "other", "during", "missing"])
def test_never_return_stale_or_nonmetal(tmp_path, monkeypatch, change):
    (add if change == "other" else annotated)(tmp_path)
    (case,) = store.cases(tmp_path)

    def replace_before_return(snapshot):
        assert change == "during" and snapshot == case
        store.remove(tmp_path, case.key, case.version, confirmed=True)
        return b"old bytes"

    deliver = store.surface_download(tmp_path, case.key, case.version, replace_before_return)
    if change == "deleted":
        store.remove(tmp_path, case.key, case.version, confirmed=True)
    if change in ("expired", "missing"):
        age = store.PHOTO if change == "expired" else store.ORDINARY
        monkeypatch.setattr(store, "_now", lambda: case.saved + age)
    assert deliver() == b""
    if change == "expired":
        (current,) = store.cases(tmp_path)
        assert not current.has_crop and download(tmp_path, current)() == b""


@pytest.mark.parametrize("revoke", ["logout", "disable", "mid_render"])
def test_protected_revision_and_role_at_download(tmp_path, station, drawn, revoke):
    users, _ = station
    supervisor = users["supervisor"]
    admin = users["administrator"]
    with access.bind(tmp_path, users["operator"]):
        triple(tmp_path, request_review=True)
        (case,) = store.cases(tmp_path)
    for role in ("reader", "operator", "administrator", "researcher"):
        with access.bind(tmp_path, users[role]), pytest.raises(access.Denied):
            download(tmp_path, case)
    with pytest.raises(access.Denied):
        download(tmp_path, case)
    with access.bind(tmp_path, supervisor):
        pending = download(tmp_path, case)
        assert pending() and "Awaiting second review" in drawn
        store.second_review(
            tmp_path, case.key, case.version, CLEAR, location=VERDICTS, confirmed=True
        )
        (revised,) = store.cases(tmp_path)
        assert report.reference(revised) != report.reference(case)
        deliver = download(tmp_path, revised, True)

        def revoke_during_render(snapshot):
            access.logout(supervisor)
            return b"old bytes"

        interrupted = store.surface_download(
            tmp_path, revised.key, revised.version, revoke_during_render
        )
    with ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(pending).result() == b""
        assert pool.submit(deliver).result().startswith(b"%PDF-")
        assert "Οι παρατηρήσεις διαφέρουν" in drawn
        assert all(report.GREEK[v] in drawn for v in VERDICTS)
        assert "shift-" not in "".join(drawn)
        events = access.activity(tmp_path, admin)
        assert any(row[1:4] == ("shift-supervisor", "manual.export", "ok") for row in events)
        if revoke == "disable":
            access.disable(tmp_path, admin, "shift-supervisor")
        elif revoke == "logout":
            access.logout(supervisor)
        else:
            assert pool.submit(interrupted).result() == b""
        assert pool.submit(deliver).result() == b""
