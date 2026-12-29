"""Reopening the same synthetic workspace without any browser session state."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_client import finish, submissions
from test_probe_client import offline_api as offline_api
from test_probe_recovery import files, reopen, run
from test_probe_ui import enter, settle
from test_review_app import button

from factoryvision import probe_api
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store


def snapshot(root):
    # Roll back even the profile receipt here to exercise the in-process check alone.
    workspace = files(root)
    return {path: path.read_bytes() for path in (*workspace, store.profile_seal(workspace[0]))}


def restore(saved):
    for path, data in saved.items():
        path.write_bytes(data)


def test_common_rollback_blocks_fresh_session_and_stale_submission(tmp_path, offline_api):
    first = run(tmp_path)
    old = snapshot(tmp_path)
    second = run(tmp_path, first, "bright")
    current = snapshot(tmp_path)
    assert len(second.rows) == 2
    restore(old)
    before = len(offline_api)
    assert reopen(tmp_path).problem == "storage"
    assert run(tmp_path, first, "bright").blocked
    assert len(offline_api) == before and snapshot(tmp_path) == old
    restore(current)
    assert reopen(tmp_path).rows == second.rows
    assert run(tmp_path, second, "dim").current[0].slot == 3
    assert submissions(offline_api) == 3


def test_both_folders_missing_cannot_provision_a_new_log(tmp_path, offline_api):
    first = run(tmp_path)
    originals = [tmp_path / client.DIRECTORY.parent, tmp_path / client.CHECKPOINT.parent]
    moved = [p.rename(tmp_path / str(i)) for i, p in enumerate(originals)]
    assert reopen(tmp_path).blocked
    assert run(tmp_path).blocked
    assert not any(p.exists() for p in originals)
    for saved, original in zip(moved, originals, strict=True):
        saved.rename(original)
    assert reopen(tmp_path).rows == first.rows and submissions(offline_api) == 1


def test_lost_reply_cannot_erase_a_committed_slot(tmp_path, offline_api, monkeypatch):
    first = run(tmp_path)
    old = snapshot(tmp_path)
    send = probe_api._call

    def drop(*args):
        result = send(*args)
        if args[1] == "POST":
            raise TimeoutError
        return result

    with monkeypatch.context() as patch:
        patch.setattr(probe_api, "_call", drop)
        uncertain = run(tmp_path, first, "bright")
    assert uncertain.blocked and uncertain.rows == first.rows
    current = snapshot(tmp_path)
    restore(old)
    assert finish(client.CheckRun(tmp_path, uncertain)).blocked
    assert reopen(tmp_path).blocked
    restore(current)
    assert len(reopen(tmp_path).rows) == 2
    assert submissions(offline_api) == 2


def test_same_length_earlier_state_cannot_trigger_recovery_writes(tmp_path, offline_api):
    db, identity, seal = client._journal(tmp_path, None, create=True)
    with store.open_store(db, identity, checkpoint=seal) as log:
        log.save(store.Record(1, "dim"))
    pending = snapshot(tmp_path)
    with store.open_store(db, identity, checkpoint=seal) as log:
        log.save(store.Record(1, "dim", "failed"))
    restore(pending)
    with pytest.raises(store.Unavailable), store.open_store(db, identity, checkpoint=seal):
        pytest.fail("A final outcome must not revert to pending")
    assert snapshot(tmp_path) == pending


def test_fresh_demo_session_stays_blocked_until_verified_refresh(source_app, offline_api):
    at, engine = source_app
    root = engine.root
    first = run(root)
    old = snapshot(root)
    second = run(root, first, "bright")
    current = snapshot(root)
    restore(old)
    assert enter(at).problem == "storage"
    assert button(at, "Run checks").disabled and not at.get("download_button")
    assert any("could not be verified" in error.value for error in at.error)
    button(at, "Refresh log").click().run()
    assert settle(at).blocked and button(at, "Run checks").disabled
    restore(current)
    button(at, "Refresh log").click().run()
    assert settle(at).rows == second.rows
    assert not button(at, "Run checks").disabled and not at.error
    assert submissions(offline_api) == 2


@pytest.mark.parametrize("rewrite", [False, True])
def test_other_owner_can_extend_but_not_replace_known_prefix(
    tmp_path, offline_api, monkeypatch, rewrite
):
    db, identity, seal = client._journal(tmp_path, None, create=True)
    empty = snapshot(tmp_path)
    first = run(tmp_path, reopen(tmp_path), "dim")
    with monkeypatch.context() as other:
        # A separate owner's memory has no prior evidence for this location.
        other.setattr(store, "_observed", {})
        if rewrite:
            restore(empty)
        with store.open_store(db, identity, checkpoint=seal) as log:
            if rewrite:
                log.save(store.Record(1, "bright"))
                log.save(store.Record(1, "bright", "failed"))
            log.save(store.Record(2, "dim"))
            log.save(store.Record(2, "dim", "failed"))
    extended = snapshot(tmp_path)
    seen = reopen(tmp_path)
    if rewrite:
        assert seen.blocked and not seen.rows
    else:
        assert not seen.blocked and seen.rows == (*first.rows, store.Record(2, "dim", "failed"))
    assert submissions(offline_api) == 1 and snapshot(tmp_path) == extended


def test_replacement_at_same_location_is_not_a_new_workspace(tmp_path, offline_api):
    left, right = tmp_path / "left", tmp_path / "right"
    original = run(left)
    other = run(right)
    assert original.identity != other.identity and original.rows == other.rows
    saved = left.rename(tmp_path / "saved")
    right.rename(left)
    assert reopen(left).blocked
    left.rename(right)
    saved.rename(left)
    assert reopen(left).identity == original.identity
    assert reopen(right).identity == other.identity
    assert submissions(offline_api) == 2


def test_location_budget_does_not_evict_or_retain_plaintext(tmp_path, offline_api, monkeypatch):
    monkeypatch.setattr(store, "_observed", {})
    monkeypatch.setattr(store, "_MAX_LOCATIONS", 1)
    left, right = tmp_path / "left", tmp_path / "right"
    assert not reopen(right).blocked and not store._observed
    first = run(left)
    assert run(right).blocked and not right.exists()
    assert len(store._observed) == 1
    ((key, (count, digest)),) = store._observed.items()
    assert len(key) == len(digest) == 32 and count == 1
    assert first.identity not in repr(store._observed)
    assert run(left, first, "bright").current[0].slot == 2
    assert submissions(offline_api) == 2


def test_legacy_observation_remains_read_only_after_directory_loss(tmp_path, offline_api):
    path, _, seal = files(tmp_path)
    path.parent.mkdir(parents=True)
    identity = store.initialize(path)
    (path.parent / "owner.id").write_text(identity, encoding="ascii")
    assert reopen(tmp_path).problem == "legacy"
    path.parent.rename(tmp_path / "earlier")
    assert run(tmp_path).blocked and not path.parent.exists()
    assert not seal.parent.exists() and not offline_api
