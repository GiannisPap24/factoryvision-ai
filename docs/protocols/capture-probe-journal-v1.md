# Capture probe journal

The offline `capture-probe` command exercises one part of milestone 6A:
request accounting across concurrent calls and process restarts. Its only
operation measures a built-in 256 × 256 pattern with the same bounded decoder
and luma calculations as Inspect. The command accepts no image payload and opens
no network listener. The existing model runner and its accounting are separate.

## Run a probe on Windows

In the activated environment, choose a new file in a trusted directory on a
local drive. Keep the identity printed by initialization with the journal.

```powershell
$journal = Join-Path $env:TEMP ("fv-probe-" + [guid]::NewGuid().ToString("N") + ".db")
$created = python -m factoryvision capture-probe --journal $journal init | ConvertFrom-Json
$journalId = $created.journal_id
python -m factoryvision capture-probe --journal $journal run $journalId 1 reference
python -m factoryvision capture-probe --journal $journal run $journalId 2 horizontal_motion
python -m factoryvision capture-probe --journal $journal status $journalId 1
```

In the same journal, submitting the same slot and condition retrieves its recorded
state. Assign distinct slots (1–64) to distinct requests. A slot cannot be
reassigned to a different condition. A `run` exits with 0 for a recorded success
and 2 for an error, failure or unconfirmed execution. A successful `status` lookup
exits with 0, including for `unconfirmed`, `failed` and `not_found`. Read the JSON
`state` to distinguish these outcomes.

## Conditions and measurements

Each condition starts from the same checkerboard with 8-pixel squares at luma
64 and 192. The dark and bright variants apply offsets of −32 and +32.
Defocus uses a Gaussian blur of radius 2. Horizontal motion averages seven
one-pixel translations of the periodic pattern. Each variant is encoded as PNG
and decoded before measurement.

| Condition | Mean brightness | Edge contrast (RMS) |
|---|---:|---:|
| `reference` | 128 | 44.63 |
| `dim` | 96 | 44.63 |
| `bright` | 160 | 44.63 |
| `defocus` | 128 | 10.98 |
| `horizontal_motion` | 128 | 23.94 |

These are synthetic reference readings. The constant offsets preserve pixel
differences because neither endpoint clips. The blur simulations reduce those
differences. Physical optics, automatic exposure, noise and the scene itself
can produce different responses.

## Request accounting

1. The caller supplies the identity returned by `init` and a slot. The journal
   verifies the identity and condition inside a SQLite transaction. If a
   matching claim exists, the caller receives its stored state immediately.
2. The first caller commits an `unconfirmed` claim before measuring. A second
   caller may see that state while the original is still working. `status` can
   be polled without triggering a measurement.
3. On success, the worker commits both scalar readings and `succeeded` in one
   transaction. A handled measurement failure records `failed`. Both outcomes
   are terminal. Process death after the claim or a failed final commit can
   leave the slot `unconfirmed` indefinitely. Repeating the request cannot
   dispatch it again.

This guarantee applies to one intact original database on a trusted local
filesystem with working SQLite locking and durability. Keep it outside shared,
synced or redirected directories. The journal contains the random ID, slot,
condition, state and successful scalar readings. SQLite can create temporary
transaction files alongside it. The ID identifies the journal and is not an
authentication credential.

Only `init` creates a file, and it refuses an existing path. Interrupted
initialization can leave an unusable file. Preserve the original journal and ID
when investigating uncertain execution. A replacement has a new identity.
Restoring an old backup or running against multiple copies with the same ID
can lose claims. A missing slot on a restored copy cannot establish that the
original request never ran.

## 6A integration checks

The [local synthetic request API](local-probe-api-v1.md) implements a separate
worker and journal for the cases below. The CLI continues to implement only
the accounting behavior described above. Its journal is incompatible with the
API store. Neither path invokes a model.

| Case | Expected behavior of the proposed interface |
|---|---|
| Startup and access | Bind only to loopback. Provision request ownership locally and require authorization for submit, status and cancellation. An unauthorized caller cannot learn whether a request exists. |
| First submission | Validate size, operation and worker capacity before reserving. Bind a client request key to its owner and the complete accepted operation. Commit the claim before dispatch. |
| Repeat submission | For the same owner, key and operation, return the recorded state. Reject a changed operation under an existing key. Polling status must never dispatch. |
| Concurrent work | Begin with one active synthetic worker and a bounded request budget. A full worker slot returns a busy response before dispatch. Duplicate submissions still receive their existing state. |
| Timeout or cancellation | Record whether dispatch was possible. Confirm worker termination and recover its resources before accepting new work. If the outcome is uncertain, retain the claim. |
| Restart or lost history | Reopen the original store, check its identity and reconcile worker ownership before admitting work. A lost or restored store requires operator reconciliation. An absent row in that store cannot authorize a replay. |

The API tests cover unauthorized requests, simultaneous submissions,
cancellation on each side of dispatch and supervisor death with a suspended
or running worker. See [Windows isolation](windows-isolation-v1.md) and
[crash containment](windows-crash-containment-v1.md) for the earlier harness.
Real-model admission remains a separate decision.
