"""Manual evidence uses generated inputs only, including the protected station tests."""

import os
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image, PngImagePlugin
from test_inspection_access import station as station
from test_visual_store import START

from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history, inspection_vault, uploads, visual_store
from factoryvision.inference import manual_store as manual

FIRST = manual.Observation("Dent", "Major")
SECOND = manual.Observation(manual.CLEAR, "None")


def frame():
    image = Image.new("RGB", (900, 600), (33, 33, 33))
    image.paste((175, 100, 23), (225, 150, 675, 450))
    out = BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Description", "metadata outside the region")
    image.save(out, format="PNG", pnginfo=metadata)
    return out.getvalue()


def add(root, **changes):
    args = dict(
        key=uuid4().hex,
        payload=frame(),
        permitted=True,
        confirmed=True,
        source="Upload",
        product="General",
        box=(25, 25, 75, 75),
        observation=FIRST,
        request_review=False,
    )
    return manual.create(root, **(args | changes))


def test_owner_explicit_crop_only_and_no_prediction(tmp_path):
    manual.expire(tmp_path)
    assert not manual.cases(tmp_path) and not list(tmp_path.iterdir())
    key = add(tmp_path)
    (case,) = manual.cases(tmp_path)
    assert case.status == "Recorded" and case.author is None
    assert case.first == FIRST and case.box == (25, 25, 75, 75)
    assert case.frame == (900, 600) and case.crop_size == (256, 171)
    stored = manual.load_crop(tmp_path, key, case.version)
    assert stored.size == case.crop_size and stored.mode == "RGB"
    assert stored.getextrema() == ((175, 175), (100, 100), (23, 23))
    raw = (tmp_path / manual.FILE).read_bytes()
    for word in (
        b"metadata outside the region",
        b"score",
        b"threshold",
        b"model_id",
        b"heatmap",
        b"grid",
        b"PNG",
        bytes([33]) * 512,
    ):
        assert word not in raw
    assert not inspection_history.browse(tmp_path).runs
    assert not visual_store.inventory(tmp_path).entries
    assert not (tmp_path / inspection_history.FILE).exists()
    assert not (tmp_path / visual_store.FILE).exists()
    with pytest.raises(manual.ManualError, match="already"):
        add(tmp_path, key=key, observation=SECOND)
    with pytest.raises(manual.ManualError):
        manual.second_review(tmp_path, key, case.version, SECOND, confirmed=True)
    with pytest.raises(manual.ManualError):
        manual.remove(tmp_path, key, case.version, confirmed=1)
    assert manual.cases(tmp_path) == (case,)
    with pytest.raises(access.Denied):
        access.initialize(tmp_path, "station-owner", secrets.token_urlsafe(27))
    manual.remove(tmp_path, key, case.version, confirmed=True)
    assert not manual.cases(tmp_path)


@pytest.mark.parametrize(
    "changes",
    [
        dict(permitted=False),
        dict(confirmed=1),
        dict(request_review=True),
        dict(request_review=1),
        dict(box=(0, 0, 100, 100)),
        dict(box=(75, 30, 30, 40)),
        dict(box=(True, 1, 25, 25)),
        dict(box=(-1, 0, 20, 20)),
        dict(box=(0, 0, 80, 40)),
        dict(box=[10, 20, 30, 40]),
        dict(source="Batch"),
        dict(product="private"),
        dict(key="invalid"),
        dict(observation=manual.Observation(manual.CLEAR, "Major")),
        dict(observation=manual.Observation("Invented", "Major")),
        dict(observation=manual.Observation("Scratch", "None")),
        dict(observation=manual.Observation(manual.UNCERTAIN, "Minor")),
        dict(payload=b"broken"),
    ],
)
def test_bad_inputs_or_permission_never_create(tmp_path, changes):
    with pytest.raises((manual.ManualError, uploads.InputRejected)):
        add(tmp_path, **changes)
    assert not list(tmp_path.iterdir())


def test_exclusion_check_and_small_rounding(tmp_path, monkeypatch):
    import hashlib

    raw = frame()
    monkeypatch.setattr(
        uploads, "protected_hashes", lambda: ({hashlib.sha256(raw).hexdigest()}, set())
    )
    with pytest.raises(uploads.InputRejected, match="excluded"):
        add(tmp_path, payload=raw)
    with pytest.raises(manual.ManualError):
        manual.coordinates((1, 1), (20, 10, 40, 70))
    assert manual.coordinates((401, 303), (0, 10, 75, 35)) == (0, 30, 301, 106)
    assert not list(tmp_path.iterdir())


def test_duplicate_parallel_submission_and_capacity(tmp_path, monkeypatch):
    key = uuid4().hex

    def save(_):
        try:
            return add(tmp_path, key=key)
        except manual.ManualError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(save, range(2))).count(key) == 1
    monkeypatch.setattr(manual, "LIMIT", 1)
    with pytest.raises(manual.ManualError, match="full"):
        add(tmp_path)
    assert len(manual.cases(tmp_path)) == 1


@pytest.mark.parametrize("bad", ["foreign", "link", "details", "reviewer", "crop"])
def test_corrupt_storage_never_treated_as_an_observation(tmp_path, bad):
    path = tmp_path / manual.FILE
    if bad == "foreign":
        path.parent.mkdir()
        path.write_bytes(b"unknown database")
    else:
        add(tmp_path)
        if bad == "link":
            os.link(path, tmp_path / "another")
        else:
            field = {
                "details": "defect='outside list'",
                "reviewer": "reviewer='forged'",
                "crop": "crop=x'01'",
            }[bad]
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("UPDATE manual_cases SET " + field)
    before = path.read_bytes()
    with pytest.raises(manual.ManualError):
        manual.cases(tmp_path)
    assert path.read_bytes() == before


def test_named_second_review_role_separation_stale_replay_and_privacy(tmp_path, station):
    users, _ = station
    admin = users["administrator"]
    with access.bind(tmp_path, users["operator"]):
        key = add(tmp_path, request_review=True, source="Camera")
        (case,) = manual.cases(tmp_path)
        assert case.author == "shift-operator" and case.status == manual.PENDING
        assert manual.load_crop(tmp_path, key, case.version).size == case.crop_size
        with pytest.raises(access.Denied):
            manual.second_review(tmp_path, key, case.version, SECOND, confirmed=True)
        with pytest.raises(access.Denied):
            manual.remove(tmp_path, key, case.version, confirmed=True)
    with pytest.raises(access.Denied):
        manual.cases(tmp_path)
    with access.bind(tmp_path, admin), pytest.raises(access.Denied):
        manual.cases(tmp_path)
    with access.bind(tmp_path, users["reader"]):
        assert manual.cases(tmp_path) == (case,)
        with pytest.raises(access.Denied):
            add(tmp_path)
        with pytest.raises(access.Denied):
            manual.second_review(tmp_path, key, case.version, SECOND, confirmed=True)
    with access.bind(tmp_path, users["supervisor"]):
        with pytest.raises(manual.ManualError):
            manual.second_review(tmp_path, key, case.version, SECOND, confirmed=False)
        manual.second_review(tmp_path, key, case.version, SECOND, confirmed=True)
        (new,) = manual.cases(tmp_path)
        assert new.status == "Observations differ" and new.second == SECOND and new.first == FIRST
        assert new.reviewer == "shift-supervisor" and new.reviewed >= new.saved
        assert new.version != case.version
        for version in (case.version, new.version):
            with pytest.raises(manual.ManualError):
                manual.second_review(tmp_path, key, version, FIRST, confirmed=True)
        with pytest.raises(manual.ManualError):
            manual.remove(tmp_path, key, case.version, confirmed=True)
        assert manual.cases(tmp_path) == (new,)
    assert not (tmp_path / manual.FILE).exists()
    cipher = (tmp_path / inspection_vault.FILE).read_bytes()
    assert all(
        value not in cipher
        for value in (
            key.encode(),
            b"shift-operator",
            b"manual_cases",
            b"Dent",
            bytes([175, 100, 23]) * 100,
        )
    )
    events = access.activity(tmp_path, admin)
    assert ("shift-supervisor", "manual.second_review", "ok") in [r[1:4] for r in events]
    assert ("shift-reader", "manual.record", "denied") in [r[1:4] for r in events]


def test_author_cannot_supply_second_opinion_even_after_promotion(tmp_path, station):
    users, password = station
    with access.bind(tmp_path, users["operator"]):
        add(tmp_path, request_review=True)
        (case,) = manual.cases(tmp_path)
    access.provision(
        tmp_path, users["administrator"], case.author, "supervisor", password, replace=True
    )
    promoted = access.login(tmp_path, case.author, password)
    with access.bind(tmp_path, promoted), pytest.raises(manual.ManualError, match="different"):
        manual.second_review(tmp_path, case.key, case.version, FIRST, confirmed=True)
    with access.bind(tmp_path, users["supervisor"]):
        manual.second_review(tmp_path, case.key, case.version, FIRST, confirmed=True)
        assert manual.cases(tmp_path)[0].status == "Observations match"


def test_retention_boundaries_no_late_review_or_extension(tmp_path, station, monkeypatch):
    users, _ = station
    now = START
    monkeypatch.setattr(manual, "_now", lambda: now)
    with access.bind(tmp_path, users["operator"]):
        key = add(tmp_path, request_review=True)
        other = add(
            tmp_path, request_review=True, observation=manual.Observation("Unclear", "Undetermined")
        )
    with access.bind(tmp_path, users["supervisor"]):
        now = START + manual.PHOTO - 1
        data = {c.key: c for c in manual.cases(tmp_path)}
        manual.second_review(tmp_path, other, data[other].version, SECOND, confirmed=True)
        now += 1
        with pytest.raises(manual.ManualError, match="changed"):
            manual.second_review(tmp_path, key, data[key].version, SECOND, confirmed=True)
        data = {c.key: c for c in manual.cases(tmp_path)}
        assert data[other].status == "Inconclusive" and not data[other].has_crop
        assert data[key].status == "Review window closed"
        with pytest.raises(manual.ManualError, match="expired"):
            manual.load_crop(tmp_path, key, data[key].version)
        with pytest.raises(manual.ManualError):
            manual.second_review(tmp_path, key, data[key].version, SECOND, confirmed=True)
        now = START + manual.ORDINARY - 1
        assert len(manual.cases(tmp_path)) == 2
        now += 1
        assert manual.cases(tmp_path) == ()


def test_restore_preserves_manual_review_and_original_expiry(tmp_path, station, monkeypatch):
    users, password = station
    now = START
    monkeypatch.setattr(manual, "_now", lambda: now)
    with access.bind(tmp_path, users["operator"]):
        key = add(tmp_path, request_review=True)
        (old,) = manual.cases(tmp_path)
    with access.bind(tmp_path, users["supervisor"]):
        manual.second_review(tmp_path, key, old.version, SECOND, confirmed=True)
        (saved,) = manual.cases(tmp_path)
    for handle in users.values():
        access.logout(handle)
    files = [tmp_path / inspection_vault.FILE, tmp_path / inspection_vault.MARKER]
    snapshot = [path.read_bytes() for path in files]
    for path in files:
        path.unlink()
    with pytest.raises(access.Denied):
        manual.cases(tmp_path)
    for path, content in zip(files, snapshot, strict=True):
        path.write_bytes(content)
    reader = access.login(tmp_path, "shift-reader", password)
    with access.bind(tmp_path, reader):
        assert manual.cases(tmp_path) == (saved,)
        assert manual.load_crop(tmp_path, key, saved.version).size == saved.crop_size
        now = START + manual.PHOTO
        manual.expire(tmp_path)
        (details,) = manual.cases(tmp_path)
        assert not details.has_crop and details.second == SECOND
        assert details.status == "Observations differ" and details.saved == START


def test_separate_protected_crops_read_on_demand_and_discard(tmp_path, station, monkeypatch):
    users, _ = station
    now = START
    monkeypatch.setattr(manual, "_now", lambda: now)
    opened = []
    read = inspection_vault._read

    def track(db, state, kind):
        if kind.startswith("manual-region-"):
            opened.append(kind)
        return read(db, state, kind)

    def sealed_count():
        with closing(sqlite3.connect(tmp_path / inspection_vault.FILE)) as db:
            return db.execute(
                "SELECT COUNT(*) FROM sealed WHERE kind GLOB 'manual-region-*'"
            ).fetchone()[0]

    monkeypatch.setattr(inspection_vault, "_read", track)
    with access.bind(tmp_path, users["supervisor"]):
        a = add(tmp_path)
        now += 1
        b = add(tmp_path, box=(0, 0, 20, 20))
        c = add(tmp_path)
        assert sealed_count() == 3
        manual.expire(tmp_path)
        selected = {case.key: case for case in manual.cases(tmp_path)}
        assert not opened
        before = manual.load_crop(tmp_path, b, selected[b].version)
        assert len(opened) == 1 and before.getpixel((0, 0)) == (33, 33, 33)
        manual.remove(tmp_path, c, selected[c].version, confirmed=True)
        assert sealed_count() == 2
        now = START + manual.PHOTO
        with pytest.raises(manual.ManualError, match="changed"):
            manual.remove(tmp_path, a, selected[a].version, confirmed=True)
        assert sealed_count() == 1
        assert manual.load_crop(tmp_path, b, selected[b].version).tobytes() == before.tobytes()
        assert len(opened) == 2 and opened[0] == opened[1]
        now = START + manual.ORDINARY + 1
        assert not manual.cases(tmp_path) and sealed_count() == 0


@pytest.mark.parametrize("damage", ["missing", "corrupt", "substitution"])
def test_missing_or_damaged_protected_crop_blocks_review(tmp_path, station, damage):
    users, _ = station
    with access.bind(tmp_path, users["operator"]):
        key = add(tmp_path, request_review=True)
        add(tmp_path, box=(0, 0, 20, 20))
        selected = {c.key: c for c in manual.cases(tmp_path)}[key]
    with closing(sqlite3.connect(tmp_path / inspection_vault.FILE)) as db, db:
        pieces = db.execute(
            "SELECT kind,data FROM sealed WHERE kind GLOB 'manual-region-*'"
        ).fetchall()
        assert len(pieces) == 2
        if damage == "missing":
            db.execute("DELETE FROM sealed WHERE kind=?", (pieces[0][0],))
        elif damage == "substitution":
            db.execute("UPDATE sealed SET data=? WHERE kind=?", (pieces[1][1], pieces[0][0]))
            db.execute("UPDATE sealed SET data=? WHERE kind=?", (pieces[0][1], pieces[1][0]))
        else:
            db.execute("UPDATE sealed SET data=? WHERE kind GLOB 'manual-region-*'", (b"damaged",))
    with access.bind(tmp_path, users["supervisor"]):
        with pytest.raises(access.Denied):
            manual.load_crop(tmp_path, key, selected.version)
        with pytest.raises(access.Denied):
            manual.second_review(tmp_path, key, selected.version, SECOND, confirmed=True)
    with closing(sqlite3.connect(tmp_path / inspection_vault.FILE)) as db, db:
        db.executemany("INSERT OR REPLACE INTO sealed VALUES (?,0,?)", pieces)
    with access.bind(tmp_path, users["reader"]):
        assert {c.key: c for c in manual.cases(tmp_path)}[key] == selected


def test_station_rolls_back_a_failed_case_insert(tmp_path, station, monkeypatch):
    users, _ = station
    save = inspection_vault.ManualRegions.save

    def interrupted(self, pixels):
        save(self, pixels)
        raise sqlite3.OperationalError("simulated storage failure")

    with access.bind(tmp_path, users["operator"]):
        first = add(tmp_path)
        with monkeypatch.context() as patch:
            patch.setattr(inspection_vault.ManualRegions, "save", interrupted)
            with pytest.raises(access.Denied):
                add(tmp_path)
        (saved,) = manual.cases(tmp_path)
        assert saved.key == first
        assert manual.load_crop(tmp_path, first, saved.version).size == saved.crop_size
        assert add(tmp_path) != first and len(manual.cases(tmp_path)) == 2
