# 6A.20 · Preparing the inference API

The Windows rehearsal checks whether one approved diagnostic request can run
within a fixed budget and survive cancellation or loss of the owner process.
It measures a generated checkerboard. There is no model loader, upload,
inspection result or application startup service in this path.

## Run the disposable check

From the installed, activated FactoryVision environment on Windows, run

```powershell
python -I -m factoryvision.inference_rehearsal
```

The command creates temporary accounts and a private test workspace, uses
two short-lived loopback listeners in sequence, then closes them and removes
the temporary files on normal exit. No existing station, credentials or camera
are needed. Exit 0 requires a verified measurement, unchanged replies to a
duplicate submission and a late cancellation, and a matching status after
reopening without action credentials. Exit 2 reports `check_failed`. Treat a
failure or incomplete output as unresolved.

The CLI and the stability runner share [one disposable reservation](stability.md#disposable-journals-and-interrupted-cycles).
They release it only after verified recovery and removal of the temporary
files. A failed CLI check can leave sensitive local evidence. It does not
export a recovery receipt. The owner-managed recovery example below applies
to callers that kept their original receipt and live sessions.

Look for `state: succeeded`, `source: synthetic`, `inference_executed: false`,
`duplicate_preserved: true` and `reopened_status_only: true`. The report gives
the policy, elapsed time from submission through polling and the worker's
observed user CPU time and peak job memory. These numbers describe one run
on this computer. They cannot establish a latency target for an AI model.

**Ελληνικά** — Η εντολή ελέγχει μία δοκιμαστική εργασία και την ανάκτηση της
κατάστασής της. Η επιτυχία αφορά τον μηχανισμό του API. Δεν εκτελείται
μοντέλο AI και δεν παράγεται απόφαση για προϊόν.

## Authorization and request shape

Use a fresh, disposable, local Windows diagnostics workspace. The trusted owner
passes two live [diagnostics sessions](local-probe-api-v1.md) to
`factoryvision.inference_rehearsal.serve(root, operator, supervisor)`. The two
aliases must differ and have the exact roles in that order. Both grants are
checked together on admission, on requests, around the durable dispatch write
and before accepting success. An administrator cannot replace either account.
Distinct accounts do not demonstrate that two people reviewed the operation.

The context yields a `Channel`. Retain its `receipt` privately before submitting.
The receipt binds the request ID, journal identity and location, actor aliases,
roles, credential generations and policy. Keep it separate from the workspace.
Never log it or copy endpoints, sessions or tokens into user interfaces.
Only the trusted owner process can call the ephemeral `127.0.0.1` listener.
It uses the [Windows caller check](local-probe-api-v1.md#windows-caller-verification)
and separate read, submit and cancel tokens for up to 120 seconds. Closing the
listener revokes its grants. No browser, cross-process or remote client is supported.

| Channel method | HTTP route | Grant and contents |
|---|---|---|
| `policy()` | GET /v1/inference-rehearsals/policy | Read. Fixed identities, limits and prohibitions. |
| `submit()` | POST /v1/inference-rehearsals | Submit. Exactly the issued JSON object below. |
| `status()` | GET /v1/inference-rehearsals/{request_id} | Read. Only the issued request. |
| `cancel()` | POST /v1/inference-rehearsals/{request_id}/cancel | Cancel. No body. |

For example, the server supplies the ID in place of these 32 lowercase hex digits.

```json
{"request_id":"0123456789abcdef0123456789abcdef","input":"reference-v1","artifact":"capture-v1","profile":"cpu-v1"}
```

The channel returns a pair of HTTP status and JSON fields. Poll while status
is 202, with a bounded wait. A 200 response may report a failed or uncertain
terminal state. Check the state before interpreting it. A missing row returns
404. Invalid fields, duplicate keys, alternate identifiers, files, URLs, numeric
overrides and image bodies are refused. The request read budget is two seconds,
4,096 header bytes and 128 body bytes. The older `/v1/probes` routes are separate.

## What the budget covers

- `reference-v1` is a locally generated, digest-pinned 256 × 256 PNG limited to
  2,048 bytes. The worker checks exact bytes before decoding. A successful
  measurement requires mean luma 128 and RMS edge contrast 128 × √(31/255).
- `capture-v1` identifies the diagnostic child program. Its digest covers the
  launcher followed by the binary SHA-256 digests of the five ordered files in
  `inference/api_rehearsal.py` with CRLF normalized to LF. The server checks
  both identities at admission and around dispatch. Changes require review.
  This assumes a trusted installation, interpreter, native libraries and OS.
- `cpu-v1` shares one worker per host process with the probe API and has no
  work queue. Two listeners can coexist. Busy admission returns 429. A
  five-second deadline starts before reserving the request. Cleanup, storage
  stalls and client polling can extend end-to-end time.
- The suspended child must be in a verified single-process Windows job with
  256 MiB commit limits for both process and job. The worker sets and reads
  back the [extended job limits](https://learn.microsoft.com/en-us/windows/win32/api/jobapi2/nf-jobapi2-setinformationjobobject).
  Windows checks the [two-second process user-time limit](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information)
  periodically. Before accepting a result the worker also checks
  [job accounting](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_accounting_information)
  in 100 ns units and rejects readings at or above the CPU limit. Reported
  milliseconds round up. Kernel time, host costs and GPU work are outside this measure.

## Cancellation and recovery

One workspace admits one request. A duplicate on the original channel returns
the existing state. The supervisor persists `reserved` and writes `dispatched`
before resuming the child. `dispatch_possible` records this durable charge.
Cancellation can move through `cancelling`. It never refunds dispatch or replaces
a completed result. A disconnect alone does not cancel. Every state has
`retry_allowed: false`.

After loss of the owner, use the same path, original receipt and live sessions
for the same accounts and credential generations. In a trusted owner process
with those objects available, inspect the state as follows.

```python
from factoryvision.inference_rehearsal import serve

with serve(root, operator, supervisor, previous=receipt) as review:
    code, report = review.status()
```

Reopening grants only reads, even for an empty journal. Recovery marks any
committed active row `interrupted` without executing it. Terminal states
`succeeded`, `cancelled`, `timed_out` and `failed` stay final. For `interrupted`
or `unknown`, reconcile the original records and confirm worker cleanup.
Preserve all files and stop if evidence is missing, relocated, inconsistent
or inaccessible. A mismatch during a multi-file write may block reopening.

The workspace holds `.factoryvision/inference-rehearsal-v1/request.sqlite3`,
its `-guard` companion and `.factoryvision/inference-rehearsal-v1.sqlite3-seal`.
The journal retains state, charge and the two synthetic readings on success.
The status route omits the readings. These files are outside inspection history
and its backups. The owner controls retention for disposable workspaces.
A local seal cannot detect a coordinated rollback or loss of every copy.

## Decisions required before real execution

No flag or request switches this protocol to real inference. A future design
needs separate owner approval and evidence for each boundary.

| Decision | Required evidence before enabling it |
|---|---|
| People and purpose | Authenticate the actual operator and approver, restrict station, operation, product and expiry, recheck revocation and record attribution under independent custody. |
| Input | Authorize provenance, rights and retention. Resolve an opaque server-issued reference to an immutable local copy. Bind byte length and digest, verify decoding and protected byte and pixel inventories, then consume the same verified bytes. The [existing input checks](../inference.md) cap single-frame JPEG/PNG at 8 MiB, 4,096 per side and 16M pixels. These ceilings grant no access. |
| Model | Approve a licensed versioned artifact and runtime. Bind category, exact weights digest, preprocessing, kernel, threshold and output contract to an authenticated manifest. Verify the approved immutable copy before loading. Preserve unavailable models and [scientific restrictions](../reproduction.md). Registry pins alone confer no execution permission. |
| Capacity | Measure per-model cold and warm latency distributions including p95, CPU, peak memory, cancellation and cleanup under representative load. Set separate deployment budgets and concurrency. Keep GPU and external access disabled pending review. |
| Incidents | Define independent durable dispatch authority, retention, privacy, audit, backup and operator escalation. Prove reconciliation across restarts without automatically replaying a possibly executed request. |
