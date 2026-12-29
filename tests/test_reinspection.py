"""Generated product, repair and alignment checks in disposable workspaces only."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from io import BytesIO

import numpy as np
import pytest
from PIL import Image, ImageDraw, PngImagePlugin
from test_follow_up import OPEN, change
from test_inspection_access import station as station
from test_manual_inspection import add
from test_traceability import ITEM, matches
from test_visual_store import OPTIONS, START, sample
from test_visual_store import clock as clock

from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import manual_store as manual
from factoryvision.inference import reinspection as repair
from factoryvision.inference import visual_case
from factoryvision.inference import visual_store as visual
from factoryvision.inference.uploads import decode_upload

AFTER = replace(ITEM, shift="PM", method="QR")
DECISION = repair.Decision(AFTER, "Polishing", "No longer visible", True, True, True, True, True)


def picture(before=True, size=(640, 480), *, blank=False):
    image = Image.new("RGB", size, "#243148")
    draw = ImageDraw.Draw(image)
    if not blank:
        draw.rounded_rectangle(
            (94, 76, 546, 404), radius=60, fill="#9aaec3", outline="#dbe9f5", width=10
        )
        draw.rounded_rectangle(
            (144, 108, 496, 372), radius=48, fill="#657c95", outline="#b6cadd", width=6
        )
        for x in (194, 446):
            for y in (151, 329):
                draw.ellipse(
                    (x - 17, y - 17, x + 17, y + 17), fill="#223448", outline="#cedee8", width=4
                )
        draw.ellipse((226, 146, 414, 334), fill="#d5dde5", outline="#41586e", width=6)
        draw.ellipse((238, 158, 402, 322), outline="#99b1c6", width=4)
        if before:
            draw.line(
                [(281, 196), (309, 223), (304, 235), (345, 258), (355, 289)],
                fill="#582915",
                width=8,
            )
    meta = PngImagePlugin.PngInfo()
    meta.add_text("Description", "metadata outside the region")
    out = BytesIO()
    image.save(out, "PNG", pnginfo=meta)
    return out.getvalue()


def original(root, *, traced=True, requested=False):
    return add(
        root, payload=picture(), production=ITEM if traced else None, request_review=requested
    )


def archive(root, source="Upload"):
    review, result = sample()
    result.original = np.asarray(decode_upload(picture()))
    value = visual_case.prepare(review, "Upload", result, **OPTIONS)
    if source == "Batch":
        from factoryvision.inference.batch import DISPLAY_SIDE

        reduced = decode_upload(picture())
        reduced.thumbnail((DISPLAY_SIDE, DISPLAY_SIDE), Image.Resampling.BILINEAR)
        crop = manual.region(reduced, value.info.box)
        value = replace(
            value, info=replace(value.info, source=source, crop_size=crop.size), crop=crop.tobytes()
        )
    return visual.save(root, value, permitted=True, production=ITEM)


def test_same_region_human_record_immutable_search_and_delete(tmp_path):
    key = original(tmp_path)
    (case,) = manual.cases(tmp_path)
    before = manual.load_crop(tmp_path, key, case.version)
    with pytest.raises(manual.ManualError):
        manual.load_after(tmp_path, key, case.version)
    manual.reinspect(tmp_path, key, case.version, picture(False), DECISION)
    (updated,) = manual.cases(tmp_path)
    assert case.version != updated.version and case.first == updated.first
    report = updated.repair
    assert report.author is None and report.production == AFTER and report.action == "Polishing"
    assert updated.production == case.production and report.conclusion == DECISION.conclusion
    assert manual.load_crop(tmp_path, key, updated.version) == before
    assert manual.load_after(tmp_path, key, updated.version) == manual.region(
        decode_upload(picture(False)), case.box
    )
    for version in (case.version, updated.version):
        with pytest.raises(manual.ManualError):
            manual.reinspect(tmp_path, key, version, picture(False), DECISION)
    (record,) = matches(tmp_path)
    assert report.action in record.detail and record.reference == key
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (21,)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT length(crop) FROM fv_reinspection").fetchone() == (256 * 192 * 3,)
        assert b"metadata outside the region" not in db.serialize()
        manual.remove(tmp_path, key, updated.version, confirmed=True)
        assert not db.execute("SELECT * FROM fv_reinspection").fetchall()


@pytest.mark.parametrize("field", ["product", "lot", "serial", "line", "view", "station"])
def test_match_is_exact_and_preserves_leading_zeroes(tmp_path, field):
    key = original(tmp_path)
    (item,) = manual.cases(tmp_path)
    wrong = replace(AFTER, **{field: "12" if field == "serial" else "new"})
    with pytest.raises(manual.ManualError):
        manual.reinspect(
            tmp_path, key, item.version, picture(False), replace(DECISION, production=wrong)
        )
    assert manual.cases(tmp_path) == (item,)


@pytest.mark.parametrize(
    "field",
    [
        "permitted",
        "comparable",
        "aligned",
        "same_part",
        "confirmed",
        "action",
        "conclusion",
        "production",
    ],
)
def test_all_confirmations_and_structured_values_before_upgrade(tmp_path, field):
    key = original(tmp_path)
    (item,) = manual.cases(tmp_path)
    with pytest.raises(manual.ManualError):
        manual.reinspect(
            tmp_path, key, item.version, picture(False), replace(DECISION, **{field: 1})
        )
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (11,)
        assert not db.execute("SELECT 1 FROM sqlite_schema WHERE name='fv_reinspection'").fetchall()


def test_missing_identity_flat_replay_wrong_size_and_bad_upload(tmp_path):
    original(tmp_path, traced=False)
    (unlinked,) = manual.cases(tmp_path)
    with pytest.raises(manual.ManualError):
        manual.reinspect(tmp_path, unlinked.key, unlinked.version, picture(False), DECISION)
    key = original(tmp_path)
    case = manual.cases(tmp_path)[0]
    for payload in (
        picture(),
        picture(False, (641, 480)),
        b"not an image",
        picture(False, blank=True),
    ):
        with pytest.raises(manual.ManualError):
            manual.reinspect(tmp_path, key, case.version, payload, DECISION)
    assert not manual.cases(tmp_path)[0].repair


@pytest.mark.parametrize("batch", [True, False])
def test_visual_versions_pin_followup_and_expiry(tmp_path, clock, batch):
    key = archive(tmp_path, "Batch" if batch else "Upload")
    original_view = visual.inventory(tmp_path)
    if not batch:
        change(tmp_path, key, OPEN)
    clock(1)
    view = visual.inventory(tmp_path)
    before = visual.load(tmp_path, view.token, key)
    with pytest.raises(visual.StorageError):
        visual.reinspect(
            tmp_path, key, view.token, picture(False), replace(DECISION, aligned=False)
        )
    visual.reinspect(tmp_path, key, view.token, picture(False), DECISION)
    again = visual.inventory(tmp_path)
    (linked,) = again.entries
    assert again.schema_version == (21 if batch else 22) and linked.repair.production == AFTER
    assert (
        linked.history == view.entries[0].history and linked.saved == original_view.entries[0].saved
    )
    assert visual.load(tmp_path, again.token, key) == before
    assert visual.load_after(tmp_path, key, again.token).size == (
        (192, 144) if batch else (256, 192)
    )
    assert "Polishing" in matches(tmp_path)[0].detail
    for token in (view.token, again.token):
        with pytest.raises(visual.StorageError):
            visual.reinspect(tmp_path, key, token, picture(False), DECISION)
    if batch:
        change(tmp_path, key, OPEN)
        again = visual.inventory(tmp_path)
        assert again.schema_version == 22
    visual.pin(tmp_path, again.token, key, confirmed=True)
    clock(30)
    expired = visual.inventory(tmp_path)
    assert not expired.entries[0].has_crop and expired.entries[0].repair == linked.repair
    with pytest.raises(visual.StorageError):
        visual.load_after(tmp_path, key, expired.token)
    clock(181)
    assert not visual.inventory(tmp_path).entries
    with closing(sqlite3.connect(tmp_path / visual.FILE)) as db:
        assert not db.execute("SELECT * FROM fv_reinspection").fetchall()


def test_invalid_timestamp_after_original_photo_deadline(tmp_path, monkeypatch):
    stamp = [START]
    monkeypatch.setattr(manual, "_now", lambda: stamp[0])
    key = original(tmp_path)
    (item,) = manual.cases(tmp_path)
    stamp[0] += 1
    manual.reinspect(tmp_path, key, item.version, picture(False), DECISION)
    stamp[0] = START + manual.PHOTO
    (expired,) = manual.cases(tmp_path)
    assert expired.repair and not expired.has_crop
    with closing(sqlite3.connect(tmp_path / manual.FILE)) as db, db:
        db.execute("UPDATE fv_reinspection SET saved=?", (stamp[0],))
    with pytest.raises(manual.ManualError):
        manual.cases(tmp_path)


def test_protected_rejected_upload_preserves_housekeeping(tmp_path, station, monkeypatch):
    users, _ = station
    stamp = [START]
    monkeypatch.setattr(manual, "_now", lambda: stamp[0])
    with access.bind(tmp_path, users["operator"]):
        old = original(tmp_path)
        (first,) = manual.cases(tmp_path)
        stamp[0] += 1
        manual.reinspect(tmp_path, old, first.version, picture(False), DECISION)
        stamp[0] += 1
        key = original(tmp_path)
        current = manual.cases(tmp_path)[0]
        stamp[0] = START + manual.PHOTO
        with pytest.raises(manual.ManualError):
            manual.reinspect(tmp_path, key, current.version, b"invalid", DECISION)
        fresh, expired = manual.cases(tmp_path)
        assert fresh.has_crop and not expired.has_crop and expired.repair
        assert manual.load_crop(tmp_path, key, fresh.version)
        with pytest.raises(manual.ManualError):
            manual.load_after(tmp_path, old, expired.version)
        stamp[0] += manual.ORDINARY
        assert not manual.cases(tmp_path)


def test_station_roles_audit_encryption_and_cascades(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["operator"]):
        first = original(tmp_path, requested=True)
        second = archive(tmp_path)
        (m,) = manual.cases(tmp_path)
        v = visual.inventory(tmp_path)
    for role in ("reader", "administrator", "researcher"):
        with access.bind(tmp_path, users[role]):
            for backend, key, token in ((manual, first, m.version), (visual, second, v.token)):
                with pytest.raises(access.Denied):
                    backend.reinspect(tmp_path, key, token, picture(False), DECISION)
    with access.bind(tmp_path, users["operator"]):
        manual.reinspect(tmp_path, first, m.version, picture(False), DECISION)
        visual.reinspect(tmp_path, second, v.token, picture(False), DECISION)
    with access.bind(tmp_path, users["reader"]):
        (m,) = manual.cases(tmp_path)
        v = visual.inventory(tmp_path)
        assert m.repair.author == v.entries[0].repair.author == "shift-operator"
        assert manual.load_after(tmp_path, first, m.version) == visual.load_after(
            tmp_path, second, v.token
        )
        assert m.status == manual.PENDING
    raw = (tmp_path / vault.FILE).read_bytes()
    assert not any(
        token in raw for token in (b"Polishing", b"gear.2", b"shift-operator", b"No longer visible")
    )
    events = access.activity(tmp_path, users["administrator"])
    for kind in ("manual", "visual"):
        assert any(e[2:4] == (kind + ".reinspect", "ok") for e in events)
    with access.bind(tmp_path, users["supervisor"]):
        manual.second_review(tmp_path, first, m.version, m.first, confirmed=True)
        (m,) = manual.cases(tmp_path)
        assert m.second == m.first and m.repair.author == "shift-operator"
        manual.remove(tmp_path, first, m.version, confirmed=True)
        visual.remove(tmp_path, v.token, None, confirmed=True)
        assert not manual.cases(tmp_path) and not visual.inventory(tmp_path).entries
    with closing(sqlite3.connect(tmp_path / vault.FILE)) as db:
        assert not db.execute(
            "SELECT 1 FROM sealed WHERE kind LIKE 'manual-region-%' OR kind LIKE 'visual-repair-%'"
        ).fetchall()


def test_competing_reinspections_record_once(tmp_path):
    key = original(tmp_path)
    (item,) = manual.cases(tmp_path)

    def submit(n):
        try:
            manual.reinspect(
                tmp_path,
                key,
                item.version,
                picture(False),
                replace(DECISION, action=repair.ACTIONS[n]),
            )
        except manual.ManualError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(submit, range(2))) == 1
    assert manual.cases(tmp_path)[0].repair
