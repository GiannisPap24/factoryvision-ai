# Development

The supported baseline is Windows AMD64, Python 3.14.10 and uv 0.13.5.
Start with [local setup](local-demo.md#first-installation). Keep the development
dependencies (the default sync includes them) and select `.venv-31410` in VS Code.
Workspace settings recommend the official OpenAI Codex extension, Python and Ruff.
Tasks and debugging are explicit; opening the folder starts no application or experiment.

## Offline acceptance

```powershell
$env:UV_PROJECT_ENVIRONMENT = Join-Path (Get-Location) '.venv-31410'
$env:UV_OFFLINE = '1'
.venv-31410/Scripts/python.exe scripts/ci_check.py --uv .tools/uv-0.13.5/uv.exe
```

See [CI details](ci.md). Initial dependency installation needs upstream access;
subsequent checks use the populated cache. The command tests fabricated inputs,
coverage, lint, format, lock, dependency compatibility, source-only distributions
and an installed-wheel application from an empty directory. It writes only local
ignored verification environments and builds. Review those before deleting them.

## Camera signal checks

The local observer in `src/factoryvision/app/camera_signal.mjs` uses the
preview and shutter markup in Streamlit 1.66.1. The CSS gate and click check
depend on the same two widget selectors. Check both after a Streamlit update.
The observer listens for stream events and checks frame timing every 250 ms
and again on a capture click. It never requests another stream. It queries
camera permission once per mount and listens for changes until unmount.
Only a browser-reported `denied` state replaces the default waiting prompt.
Check the native placeholder, framing hint and preview together after upgrades.

On fresh video, the observer samples the existing track's `getSettings()`
and `getCapabilities()` at most once per second during uninterrupted preview.
The [Image Capture specification](https://w3c.github.io/mediacapture-image/#meteringmode)
defines the mode names. Display only known labels. Test the current mode
independently of the list of available modes. Absent or throwing metadata
must leave the shutter guard operational. Pause, still capture, permission
loss and track changes must remove previous values.

Run `node --test tests/camera_signal.test.mjs` separately with Node 24 for
the simulated stream, clock and permission checks. No npm installation is needed.
The Python suite checks mounting, teardown and both product categories.
For a device-free denial check, serve a separate loopback test instance with
the response header `Permissions-Policy: camera=()`. Confirm that the browser
reports camera access as blocked before selecting Camera. Check the denial
message, Stop and Restart, then switch to Upload with the keyboard. The message
should clear and a permitted synthetic PNG should preview without a model.
This tests a policy block. Record prompt interaction separately.
For browser acceptance, use generated video to check a pause longer than
two seconds, resumption, stream removal and an accessible status message.
Follow the [operator checklist](local-demo.md#checking-a-physical-camera)
for separately authorized hardware checks.

## Useful explicit commands

```powershell
.venv-31410/Scripts/python.exe -m factoryvision validate-manifest tests/fixtures/synthetic-manifest.json --json
.venv-31410/Scripts/python.exe -m pytest tests/test_app.py tests/test_catalog_demo.py tests/test_reporting.py
.venv-31410/Scripts/python.exe scripts/debug_catalog_demo.py
.venv-31410/Scripts/python.exe -m factoryvision.app
```

The module form is the verified CLI entry point. The generated console executable
may be blocked by local Windows application-control policy; do not bypass policy.
Use **FactoryVision: debug catalog and synthetic demo** for a dataset-free debugger
session. Six definitions, three demo validation rows and null inference scores are expected.

## Optional synthetic API check

`python -m factoryvision.probe_api` runs the [local HTTP self-check](protocols/local-probe-api-v1.md).
Check for `"roles_checked": true` and `"token_rotated": true` in the output.
For a Python client, use the [scoped example](protocols/local-probe-api-v1.md#trusted-owner-integration).
Plain `serve(path, identity)` grants status only. Keep the client and listener
in the same Windows process. Run `python scripts/check_probe_caller.py` to
check [caller verification](protocols/local-probe-api-v1.md#windows-caller-verification)
with two disposable journals. For each of JSON and PNG submission, a separate
process receives valid temporary grants through a private stdin pipe and
must receive four denials (list, status, submit and cancel). The owner then
exercises the same routes. Expect `"other_process_denials": 8` and
`"owner_verified": true`. Never use personal credentials for this check.

Both commands open ephemeral loopback sockets and close them on exit.
Run them separately from offline acceptance. Handler tests use in-memory requests. The
installed smoke check exercises worker and journal recovery without HTTP calls.
It checks that a fresh process refuses a joint workspace rollback. The smoke
check, restart tests and session script point `LOCALAPPDATA` at temporary
storage outside their disposable workspaces. Keep that isolation in place
when testing [continuity after restart](protocols/local-probe-api-v1.md#continuity-after-restart).

For [request recovery](protocols/local-probe-api-v1.md#review-a-lost-reply),
run `python -m pytest -q tests/test_probe_review.py tests/test_probe_ui.py`.
These tests use temporary profiles, fabricated records and the offline handler.
They cover lost submission, status and cancellation replies, another owner
occupying the expected slot, mismatched records and interrupted work with
and without a recorded dispatch. No test resets the operator's log.

For the [independent activity log](protocols/local-probe-api-v1.md#independent-activity-log)
and [read-only verification](protocols/local-probe-api-v1.md#verify-the-original-workspace),
run `python -m pytest -q tests/test_probe_audit.py tests/test_probe_verify.py tests/test_probe_verify_ui.py`.
Verification tests cover active and uncertain records, partial commits,
missing or conflicting files, full capacity and a fresh interpreter.
They compare file identity, contents and write times before and after the
command or button click and check that the process observation table remains
unchanged. The UI tests also compare the API call list and the loaded view,
including after a lost reply or a new slot from another session.
For [retained copies](protocols/local-probe-api-v1.md#compare-with-a-retained-copy),
run `python -m pytest -q tests/test_probe_reference.py tests/test_probe_reference_ui.py`.
A fresh-process test restores all live files in place and retains a later
copy. Live verification succeeds on the older snapshot and comparison
detects the discrepancy. Other cases include an exact match, an extension,
an interrupted request, unsuitable paths and the 256-event bound.
For [diagnostics roles](protocols/local-probe-api-v1.md#local-diagnostics-accounts),
run `python -m pytest -q tests/test_probe_accounts.py tests/test_probe_accounts_ui.py`.
Use disposable accounts and temporary workspaces. Check denied direct calls,
blocked dispatch after revocation, expired sessions, missing or replaced account
files, password changes, permission changes and sign-out between people.
For manual testing, keep the Windows profile, launch directory and any audit
storage separate from the owner's actual files. Do not initialize the working
checkout just to exercise the forms.

For [account activity](protocols/local-probe-api-v1.md#account-activity), run
`python -m pytest -q tests/test_probe_activity.py tests/test_probe_activity_ui.py`.
Exercise two operators, review scopes, cancellation before and after the
dispatch decision, duplicate requests, automatic outcomes and revocation.
Check tampered and truncated activity, lost activity commits, legacy records,
role changes, and that audit outputs contain no account names. Verify the
supervisor filters and sign out before another person uses the browser.

For [activity archives](protocols/local-probe-api-v1.md#activity-retention-and-archives),
use an isolated Windows profile path and a separate temporary directory.
Exercise native DPAPI, stale and cancelled previews, account revocation,
full review capacity, unavailable files, interrupted writes, and replay
across the last allowed segment. Compare the request evidence before
and after a move. Test both a populated version 1 database and a fresh
installation. Never point tests at operator storage.

For [offline station replacement](protocols/local-probe-api-v1.md#offline-backup-and-station-replacement),
use only synthetic diagnostics, throwaway keys and distinct temporary
source, replacement, profile, archive and backup directories. Run
`tests/test_probe_backup.py` and `tests/test_probe_backup_ui.py` on Windows.
Exercise both log modes, interrupted writes, tampering, old receipts,
later reference events, missing archives, disabled accounts, a fresh
administrator password and the next slot after a restart. Confirm the
original evidence stays unchanged and the signed-out screen reveals no
recovery details. Keep test keys and generated files out of distributions.

The suite clears the audit, reference and archive directory settings and
the required-login flag. Test workspaces, profile roots and audit folders
are siblings inside disposable storage. A separate interpreter checks joint
loss and rollback. This simulates separate retention on one machine.
The direct session check below uses the standard local journal.

For a longer check, run `python scripts/check_probe_session.py`. It uses a
new temporary workspace and exercises 64 single-frame submissions, each
followed by checking the timing JSON and reopening and comparing the saved
records. It checks refusal at
capacity, worker and listener thread cleanup, and reports Windows process
handle counts and client latency. The default has no interval. For a low-duty
session use `--interval-seconds 155` (roughly 163 minutes). A quick check
with `--slots 5` covers all five conditions without testing capacity. The
script uses actual loopback connections and is separate from offline CI.
It never uses the application's log, images or model files.

## Research boundaries

`integration_tests/` and research/debugging scripts are opt-in and can read real
assets or train models. They are not part of source-only acceptance. Read each
entry point and [reproduction prerequisites](reproduction.md) before use; do not
run the unrestricted integration suite or reopen completed official evaluations.
New experiments require separately prepared data, approvals and fresh run identities.

Keep source, tests, public documentation and `uv.lock` trackable. Datasets, runs,
private reports, environments, caches, unreviewed screenshots and weights remain excluded.
The five reviewed README screenshots are repository-only presentation assets;
they are deliberately excluded from packages. Keep that boundary when updating docs.
Review staged content before committing. The source is now public; follow the
[reviewed update procedure](publication.md#future-source-updates) for later authorized pushes.
