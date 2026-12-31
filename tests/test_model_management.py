"""Version records and the generated, non-executing release exercise."""

from dataclasses import replace

import pytest
from test_inspection_access import station as station
from test_model_registry import coordinator

from factoryvision.inference import inspection_access as access
from factoryvision.inference import model_management as mm
from factoryvision.inference import model_registry as registry


def test_only_unchanged_public_records_match(tmp_path):
    records = registry.registry_records(coordinator(tmp_path))
    for row in records:
        raw = registry.json_bytes(row)
        assert mm.compare_export(tmp_path, records, row, raw) == mm.MATCH
        other = next(r for r in records if r != row)
        assert mm.compare_export(tmp_path, records, other, raw) == mm.OTHER
        changed = replace(
            row,
            catalog=replace(
                row.catalog, available=True, verified_artifact_sha256=row.experiment.artifact_sha256
            ),
        )
        assert mm.compare_export(tmp_path, records, row, registry.json_bytes(changed)) == mm.CHANGED
        assert mm.compare_export(tmp_path, (changed,), changed, raw) == mm.CHANGED
        for untrusted in (
            raw + b" ",
            raw.replace(row.experiment.artifact_sha256.encode(), b"a" * 64),
            b"[]",
            b"\xff",
        ):
            assert mm.compare_export(tmp_path, records, row, untrusted) == mm.UNKNOWN
    for invalid in (b"", b"0" * (mm.MAX_BYTES + 1), "{}", bytearray(b"{}")):
        with pytest.raises(registry.RegistryInvalid):
            mm.compare_export(tmp_path, records, records[0], invalid)
    with pytest.raises(registry.RegistryInvalid):
        mm.compare_export(tmp_path, records[1:], records[0], raw)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("case", mm.CASES)
def test_blocked_targets_and_verified_return(tmp_path, case):
    plan = mm.exercise(case)
    assert plan.current.generation == 2
    if case not in (mm.READY, mm.RESTORE):
        assert plan.blocked
        with pytest.raises(registry.RegistryInvalid):
            mm.advance(tmp_path, replace(plan, blocked=None), confirmed=True)
        with pytest.raises(registry.RegistryInvalid):
            mm.exercise(case, switched=True)
        return
    selected = mm.advance(tmp_path, plan, confirmed=True)
    assert selected.current == plan.target and selected.current.generation == 3
    if case == mm.RESTORE:
        assert selected.blocked and not selected.target.present
        with pytest.raises(registry.RegistryInvalid):
            mm.advance(tmp_path, selected, confirmed=True)
        with pytest.raises(registry.RegistryInvalid):
            mm.exercise(case, restored=True)
    else:
        restored = mm.advance(tmp_path, selected, confirmed=True)
        assert restored.restored and restored.current == plan.current
        with pytest.raises(registry.RegistryInvalid):
            mm.advance(tmp_path, restored, confirmed=True)


def test_no_arbitrary_release_or_implicit_confirmation(tmp_path):
    plan = mm.exercise(mm.READY)
    with pytest.raises(registry.RegistryInvalid):
        mm.exercise("unregistered")
    with pytest.raises(registry.RegistryInvalid):
        mm.exercise(mm.READY, switched=True, restored=True)
    for choice, confirmed in [
        (None, True),
        (plan, 1),
        (plan, False),
        (replace(plan, target=plan.current), True),
    ]:
        with pytest.raises(registry.RegistryInvalid):
            mm.advance(tmp_path, choice, confirmed=confirmed)


def test_access_required_again_for_both_actions(tmp_path, station):
    users, _ = station
    rows = registry.registry_records(coordinator(tmp_path))
    raw = registry.json_bytes(rows[0])
    plan = mm.exercise(mm.READY)
    with access.bind(tmp_path, users["supervisor"]):
        assert mm.compare_export(tmp_path, rows, rows[0], raw) == mm.MATCH
        plan = mm.advance(tmp_path, plan, confirmed=True)
    with pytest.raises(access.Denied):
        mm.advance(tmp_path, plan, confirmed=True)
    for role, session in users.items():
        if role == "supervisor":
            continue
        with access.bind(tmp_path, session):
            with pytest.raises(access.Denied):
                mm.compare_export(tmp_path, rows, rows[0], raw)
            with pytest.raises(access.Denied):
                mm.advance(tmp_path, plan, confirmed=True)
