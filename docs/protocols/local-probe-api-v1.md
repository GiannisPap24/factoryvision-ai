# 6A · Local synthetic request API

This Windows experiment measures the five fixed patterns in the
[capture probe](capture-probe-journal-v1.md). It exercises request ownership,
bounded execution and recovery. The only image bodies accepted are exact copies
of the five built-in PNGs. No endpoint accepts user images, filenames, URLs,
weights, Python code, model selections or device commands. The worker returns
scalar readings only. Success measures software behavior only.

The separate [6A.20 rehearsal](inference-rehearsal-v1.md) restricts requests
to one generated reference, checks two diagnostic roles and measures CPU and
memory. Its routes and recovery records are separate from this protocol.

## Run the self-check

From the [activated Windows environment](../development.md), run

```powershell
python -m factoryvision.probe_api
```

This command uses a new temporary directory and two short-lived loopback
listeners in sequence. It checks a status-only view and denies a submission
credential used for reading. It then submits a reference request,
polls it and confirms that cancelling a completed request preserves its result.
It reopens the journal, checks that the old token is rejected and submits the
same request again. A successful JSON result includes
`"source": "synthetic"`, `"inference_executed": false`,
`"state": "succeeded"`, `"luma_mean": 128.0`, `"token_rotated": true`,
`"roles_checked": true` and `"reopened": true`. A failure
exits with code 2 and a fixed diagnostic. No listener remains after the check.
The original `capture-probe` CLI remains independent.

## Workbench client

[Capture diagnostics](../model-catalog-demo.md#capture-diagnostics) is a second
entry point. Only the local Streamlit process calls the HTTP API. The browser
receives the displayed results and generated previews. It receives no bearer
credentials or API address. No API listener runs at application startup. Opening
diagnostics or refreshing an existing log starts a short-lived listener to read
the records. Preview at an unused path needs no API connection or new files.
A process-wide permit admits one Demo action at a time, including
opening a log. Other sessions receive a busy message. They never queue work.

**Run checks** allocates one new slot per selected condition in order, waiting
for each success before submitting the next. A background thread owns the
listener for the sequence. A Streamlit fragment reads progress snapshots.
Rendering, reconnecting and refreshing never submit a measurement. The client
compares the open log with acknowledged results and stops on a stale view.
After an unconfirmed response, refresh the log before any further action.
Opening an existing journal can mark a previously active slot as interrupted.

The client accepts at most 16 KiB for the record list and 1 KiB for a single
reply. It checks lengths, duplicate keys, synthetic origin, inference flag,
slot identity, state and readings before displaying results.

### Built-in frame transfer

The server-side Demo client generates the same PNG shown by the preview.
An explicit `Scope(first, plan, frames=True)` permits the frame route for
those slots and conditions. An ordinary JSON submission cannot replace a frame.
The standalone owner example below uses the original JSON route. It has no
frame permission. These grants do not change the journal schema or allow a
second reservation of an existing slot.

1. Authenticate and enforce the request deadline, media type and byte limit.
2. Check the slot, condition and exact PNG bytes against the fixed generator
   before reserving work. A different encoding, metadata change, truncation,
   trailing data or another pattern fails without dispatch.
3. Place at most 2,048 bytes on an anonymous 64 KiB pipe and close the writer.
   Commit possible dispatch before resuming the Windows worker. The worker
   reads a bounded frame, checks exact equality again and decodes those bytes
   with the same input measurements used in Inspect. Neither the command line
   nor the journal contains a PNG.
4. Return only scalar results after cleanup. The client times PNG preparation,
   submission and waiting for the terminal reply with a monotonic clock. The
   last interval includes polling and scheduling. Listener startup and shutdown
   are excluded. These measurements do not measure model speed.

The optional `synthetic-frame-timing-v1` download contains the planned conditions
and confirmed terminal responses from the current action, with byte counts
and nanosecond intervals. Refreshing or leaving clears those observations.
No download is offered on uncertain execution or an unverified log.
Before preparing the download, the client checks slot order, delivery identity,
integer timings, byte counts against each generated PNG and the sequence ending.
Only the last reply can be unsuccessful. A shortened sequence of successes
requires an explicit stop between requests. The five-condition comparison
uses the same checks and only the reference from that action.

## Trusted owner integration

Use a private working directory on a trusted local volume with stable file IDs.
The caller owns the server lifecycle and the original journal. The following
example runs once with a **new** file. Retain the journal identity separately.
For a later launch, use the same path and identity with `serve`. Do not repeat
initialization or start from a restored copy.

**Migration for Python callers.** Create the client connection in the same
Windows process as `serve`. A separate client executable, subprocess or proxy
cannot reuse the endpoint. Plain `serve(path, identity)` opens for
status only. Pass the intended scope explicitly to request a measurement.
The old practice of sending `endpoint.token` for every operation will receive
HTTP 403 on a write. The workbench selects the required credential internally.

```python
import time
from http.client import HTTPConnection
from pathlib import Path

from factoryvision.inference.probe_service import Scope
from factoryvision.inference.probe_store import initialize
from factoryvision.probe_api import serve

path = Path("probes.sqlite3")
identity = initialize(path)
with serve(path, identity, scope=Scope(1, ("dim",))) as endpoint:
    def request(method, route, credential, body=None):
        if credential is None:
            raise RuntimeError("The listener did not grant this operation.")
        headers = {
            "Authorization": f"Bearer {credential}",
            "Content-Type": "application/json",
        }
        client = HTTPConnection("127.0.0.1", endpoint.port, timeout=4)
        try:
            client.request(method, route, body, headers)
            reply = client.getresponse()
            return reply.status, reply.read(1024)
        finally:
            client.close()

    code, outcome = request(
        "POST", "/v1/probes", endpoint.submit_token, b'{"slot":1,"condition":"dim"}'
    )
    until = time.monotonic() + 12
    while code == 202 and time.monotonic() < until:
        time.sleep(0.05)
        code, outcome = request("GET", "/v1/probes/1", endpoint.token)
    print(code, outcome)
```

Leaving the context requests cancellation of active work and waits for worker
cleanup. A client timeout or disconnection alone never cancels a request. If
the response was lost, look up the original slot. Keep credentials in memory.
Never print them, put them in a URL, save them in the journal or pass them to the worker.

## Windows caller verification

The client and listener share one trusted application process. Before opening
the journal, the listener checks Windows API availability and captures the
process ID, primary token ID, logon identifier and Windows session ID.
[GetTokenInformation](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-gettokeninformation)
uses query-only access to the current process token. The
[token instance and logon identifiers](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-token_statistics)
stay in memory. The Windows check needs no account name or directory lookup.

The listener uses an exclusive IPv4 loopback bind. After validating the grant
and operation, it looks up the **client** end of the accepted socket in
[GetTcpTable2](https://learn.microsoft.com/en-us/windows/win32/api/iphlpapi/nf-iphlpapi-gettcptable2).
Exactly one [TCP row](https://learn.microsoft.com/en-us/windows/win32/api/tcpmib/ns-tcpmib-mib_tcprow2)
must match both addresses and both ports in the sending direction, be
established and belong to this live process. The reverse row describes the
server. A match also requires the original primary token and session.
The handler repeats the check if it must read more body bytes. The original
request deadline and grant expiry still apply. HTTP identity headers carry
no authority.

A failed startup check prevents opening the journal through `serve`. A failed
lookup during a request returns 403 before service access. Missing, stale or
ambiguous rows, native failures and oversized snapshots all deny access.
The table is system-wide. Its temporary buffer is bounded to 2 MiB with at
most three calls including sizing. No table or caller identifiers enter
responses, journal records, independent event logs or exports.

This verifies a local connection owner at admission. It cannot identify a
person behind a Streamlit tab, distinguish code inside the trusted process,
detect thread impersonation or guarantee who uses a duplicated socket.
A TCP snapshot can change after lookup. Keep the listener private. Separate
executable clients would need their own reviewed authentication design.

## Local diagnostics accounts

Use this optional mode when different people take turns running the synthetic
**Demo → Capture diagnostics** workflow on one trusted Windows station.
A new workspace defaults to **Single-user mode**. The account check covers
the workbench diagnostics and its audit commands. Other tools, inspection
data and the separate API self-check stay under the workstation owner's control.

### Set up shared access

1. Stop other instances. Use the original launch directory and Windows
   profile with the [installed environment](../local-demo.md#first-installation).
   Keep the terminal and local files private. Choose a short pseudonymous ID
   (3–32 lowercase ASCII letters, digits or hyphens, first character a letter).
   Use a unique password of 15–128 characters, separate from Windows.
2. Run the first command **once** at a trusted terminal. It prompts for the
   administrator ID and a new password twice. The console refuses redirected
   input or an unmasked password prompt. Never put passwords in arguments,
   settings, screenshots or shell history.
3. Set the environment variable in **each** shared launch and audit shell
   and start the application. This also protects an accidentally empty root.

```powershell
.venv-31410/Scripts/python.exe -m factoryvision.probe_accounts init
$env:FACTORYVISION_PROBE_REQUIRE_LOGIN = '1'
.venv-31410/Scripts/python.exe -m factoryvision.app
```

In Demo, sign in as the administrator and add a separate ID per user.
There is one administrator and a maximum of 64 accounts including disabled
ones. **Replace access** sets a new password and role and enables that account.
**Disable account** keeps the ID reserved. Neither action can target the
administrator. All users, including the administrator, can change their own
password from the original directory in a private terminal with
`python -m factoryvision.probe_accounts password` in the activated environment.
Change the initial password before using the station and avoid browser password
saving. An administrator who issued a password can know it until it is changed.

| Signed-in role | Permitted actions |
|---|---|
| Operator | Open and refresh the diagnostics log, view readings, run a permitted plan and request cancellation. Opening or refreshing can record interruptions. |
| Supervisor | Read request states with **Review local log** when independent logging is off. Otherwise use **Verify history** or **Compare history** in the separate review launch. Audit commands are `inspect`, `verify` and `compare`. No listener, recovery or dispatch. |
| Administrator | List, add, replace or disable non-administrator access. Prepare a new independent log with `probe_audit prepare` before first use. Preview and confirm activity archives. No run, verification or history browser. |

Always run `python -m factoryvision.probe_audit` commands from this same
root, including `inspect`. Authentication uses the launch directory. An
external file has no way to enforce roles on a reader with direct file
access. Keep that file and the console under trusted custody. For an
unenrolled, single-owner root, the original commands below still apply.

### Limits and recovery

- Five failed passwords for an ID pause sign-in for one minute. Password
  verifiers use a fresh 16-byte salt and [scrypt](https://docs.python.org/3.14/library/hashlib.html#hashlib.scrypt)
  with N = 32768, r = 8, p = 3 and a 32-byte result, one derivation per
  process at a time. See the [OWASP parameter choices](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#scrypt).
- Sessions last at most 15 minutes without renewal. The running page checks
  the session every ten seconds. Sign out before leaving the station.
  Disabling an account, replacing access or changing its password invalidates
  existing sessions on the next check. Revocation prevents new admission.
  An already dispatched worker can still finish and record its outcome.
- The private account store is `.factoryvision/probe-access/accounts.sqlite3`.
  Its separate marker `.factoryvision/probe-login.required` binds it to the
  original local path and file identity. Either artifact or the presence of
  the launch variable (even if empty) requires login. An incomplete pair,
  a replaced file or unexpected SQLite sidecar blocks access. Preserve the
  files and ask the owner to investigate. There is no automatic reset,
  repair or recovery of a lost administrator password. Losing both
  artifacts and the launch setting across a restart can restore single-user
  behavior. Keep the setting outside the workspace.
- This identifies a local account at the time of access. It does not prove
  who knows its password. The request journal, activity log and timing exports
  do not gain account IDs. Their existing formats cannot attribute a request
  to a person. See the [trust assumptions](../../SECURITY.md).

## Account activity

With [local diagnostics accounts](#local-diagnostics-accounts), **Demo →
Account activity** gives the signed-in supervisor a private timeline.
The regular request log, independent activity log, retained copy, HTTP
responses and timing reports keep their original, account-free formats.
Single-user launches and standalone synthetic tools have no signed-in actor.
No account gets credit for earlier work.

| Event | Meaning |
|---|---|
| Run requested | The service accepted a new reservation under the operator's current grant. A duplicate slot lookup adds no new reservation. |
| Dispatch authorized | The service recorded a possible dispatch under the same operator grant. Only a separate measured result establishes success. |
| Cancel requested | The service accepted a cancellation for an active request. A repeat or a request that was already final adds no cancellation. |
| System | The service recorded the outcome, including a possible cancellation, timeout or interruption. Cleanup after sign-out and automatic recovery cannot impersonate an operator. |
| Local log reviewed | A supervisor read the local request states, including an empty log. This is separate from verifying independent evidence. |
| History verification or retained copy comparison | A supervisor requested a check via Demo or the console. The result records the checked request and event counts and any reference coverage. An unverified check supplies no coverage. |
| External log inspected | The supervisor's successful `inspect` command read a separate file. Its event count does not establish a link to this workspace. |

A check of requests 01–03 describes the snapshot at that point. It cannot
cover request 04 or later changes to an earlier request. A comparison can
cover fewer retained events than the current live log. The review does not
grant a retry. Viewing or filtering the timeline is read-only. Sign-ins,
denied calls, account management, page views, polling and jobs stopped
before admission are outside this record.

### Storage and failure handling

On first tracked use, the account store gains two private tables in one
transaction. The original account rows and verifiers remain intact.
Older applications that only understand the phase 15 schema will reject
this updated store. Keep the workspace, account files and profile together.
Do not reset or downgrade the database to regain access.

The service derives the actor from the server session and confirms the
current grant inside the write transaction. An event contains a sequence
number, UTC time from the station clock, a store-specific pseudonymous
account reference when applicable, a fixed action, and either the request
number and pattern or the review outcome and scope. The action determines
the role at the time. Replacing access or disabling an account preserves
prior labels. Never reassign an ID to another person. The supervisor view
resolves the reference against the local accounts. No password, session
token, image, path, raw measurement or free-form user text enters a row.

Before returning names or writing more events the app checks the sequence,
row count and chained digest. The request fingerprint covers journal identity,
binding and state. A separate initial fingerprint fixes the earlier requests
before the first tracked transition. A successful review can also establish
the initial snapshot. The supervisor view checks the current request files
without opening a listener or recovering work. Verification and comparison
leave the original evidence untouched and record their outcome separately
in the account database.

The account and journal writes are separate commits. If the journal advanced
but the account write failed, the last tracked fingerprint disagrees. New
work and the timeline stay blocked. Keep all original files and investigate
with the owner. Never recover by replacing one component or retrying an
unconfirmed request. A missing timeline cannot establish that no work ran.
The checks can detect a damaged entry or a missing suffix against the saved
head. They cannot establish custody, prove who held a password, validate
the workstation clock, or exclude deliberate rewriting or a coordinated
rollback. See [security boundaries](../../SECURITY.md).

Each live segment allows 2,048 rows, reserving room for an initial binding
and four transitions per request for all 64 slots. Up to 1,791 supervisor
reviews fit. At the review limit further reviews cannot be recorded or
presented as successful. A valid timeline remains readable.

## Activity retention and archives

This policy covers signed-in synthetic diagnostics only. Keep the complete
history. Review it when the oldest visible live action reaches 90 days on
the station clock or when at most 50 supervisor reviews remain. These
are reminders. A maintenance window can come earlier. No timer discards
data. Agree a separate disposal and custody policy before any real use.

**Set up the station.** Use the existing enrolled Windows workstation.
First preserve its original stores and arrange protected, independently
held copies. The owner must create a dedicated private local directory
per station with restricted access. Use durable storage that stays available
across restarts and is protected from cleanup. Never use a temporary folder.
The app refuses drives that [Windows identifies as RAM disks](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getdrivetypew).
A local drive type alone cannot guarantee persistence.
Use an absolute path outside the
workspace, user profile, local app data, independent log and retained
copy directories. No parent or child overlap, network paths or links.
Keep the usual independent log setting if enabled. For example, in the
launch shell of an already enrolled station use

```powershell
$env:FACTORYVISION_PROBE_REQUIRE_LOGIN = '1'
$env:FACTORYVISION_PROBE_ARCHIVE_DIR = 'D:/Private/DiagnosticsArchives'
.venv-31410/Scripts/python.exe -m factoryvision.app
```

Set the archive directory on every subsequent launch including supervisor
and audit command shells. Never supply a path in the browser. The first
successful move upgrades the account database from version 1 to 2.
Preview leaves the version untouched. Keep an archive-aware version
installed. Older clients will refuse version 2.

**Move the live records.** Follow [Archive activity](../model-catalog-demo.md#archive-activity)
as the administrator. Wait for maintenance access with no active or
uncertain work. Leave retained-copy comparison mode first. A preview
shows totals only. Confirmation rechecks authority, history, destination
and plan. If any check fails, stop and investigate. The entire live
segment moves at once, including any technical binding. A confirmed
move frees the review slots used in that segment. The lifetime limit of
64 requests, earlier attribution gaps, original request files, independent
log and its retained copy stay unchanged.

**Keep every file.** The app creates at most eight files,
`activity-0001.fvac` through `activity-0008.fvac`, each at most 1 MiB.
It uses [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
for the current user, with no plaintext fallback. It flushes and reads
back the new file, compares encrypted and decrypted bytes, then records
a receipt in the private account database. The receipt binds the file
digest, sequence boundary, chain head, administrator reference and time.
The transaction removes only the verified live rows and checks full replay
before commit. All later activity reads and writes check the entire chain.
Supervisors can filter across segments and inspect verified receipts.
At eight files, plan further storage with the owner while capacity remains.
The app never replaces a file or resets the sequence.

**If interrupted or unavailable.** Stop new work. Preserve every file,
including partial or unclaimed ones. A failed operation may have created
a file without committing a receipt. The app never adopts such a file.
Verify the launch settings, permissions, original Windows profile, account
database and markers, journals and exact archived bytes with the owner.
If a required archive is missing, damaged or unreadable, the timeline and
tracked writes fail closed. Never reset enrollment, modify a receipt or
overwrite a file to resume. After access is restored, have a supervisor
check the complete timeline and original log before resuming. If the
evidence cannot be reconciled, keep the station paused. See
[security boundaries](../../SECURITY.md) for recovery limits.

## Offline backup and station replacement

The station owner prepares for the loss of a signed-in Windows **6A
diagnostics** workspace. This tool covers the synthetic request log,
confirmed scalar measurements, account IDs and roles, live and archived
activity, and the independent event chain if enabled. No images, models,
Inspect history, Defect Memory, Windows profile, passwords, login verifiers
or sessions are included. Keep the compatible app installer separately.

### Create a verified snapshot

1. Stop the app and other diagnostics processes. Confirm there is no busy,
   unknown or interrupted work. Resolve discrepancies with the owner first.
   Use the original launch folder and Windows profile. Keep the original
   audit and archive settings if used. Leave retained-copy review mode.
2. Use a private, interactive Windows console with no recording, transcript,
   redirection or shared screen. Use an existing restricted, durable local
   backup directory outside the station, profile, audit and archive trees.
   Plan a separate protected failure domain, such as offline removable
   storage. A second folder on the same disk cannot cover disk loss.
3. From the enrolled workspace run the following with the appropriate
   installed Python and a **new** file name for each generation.

```powershell
$python = 'C:/FactoryVision/env/Scripts/python.exe'
$env:FACTORYVISION_PROBE_REQUIRE_LOGIN = '1'
$file = 'E:/Private/Backups/line-a-001.fvbk'
& $python -I -m factoryvision.probe_backup create --file $file
```

Sign in as the diagnostics administrator and confirm **CREATE**. Record
the one-time display of the 64 hexadecimal characters of the recovery key
in separate secure custody. Retype it when prompted. Never place secrets
on the command line or in the workspace. A successful write is flushed,
read back, decrypted and checked before the tool prints the verified
summary. Record the full SHA-256, date, station, request count and last
known work independently from the file and key. Close the private console.
Keep earlier good generations until the latest one is independently verified.
Repeat after important changes and before planned station maintenance.
No background job or deletion policy is installed.

### Verify without the original station

Use a compatible installed copy of FactoryVision on a trusted Windows
machine. Use the same Python and file variables with their current paths.
Supply the latest SHA-256 from the independent record and the matching
key at the prompts. No workspace is created. Check the printed counts
and timestamp against the owner's record.

```powershell
& $python -I -m factoryvision.probe_backup verify --file $file
```

If there is a separately held copy of the original independent event log,
add `--reference 'F:/Private/Retained'` to **both** verify and restore.
The tool checks that the entire retained event file is a prefix of the
authenticated source history. A newer, different or unreadable copy blocks
the operation. An older matching prefix alone cannot prove freshness.
A backup without the original independent log cannot support this option.

### Recovery readiness (6A.19)

Run this check on the **original enrolled synthetic station**, with the
workbench stopped and its independent event log and archive settings intact.
Use the private console and variables from the creation procedure. Keep
the latest trusted fingerprint, key and a complete copy of the event log
in separate custody. Use local, disjoint directories outside the workspace
and profile. Never use an inspection backup for this operation.

```powershell
$reference = 'F:/Private/Retained'
& $python -I -m factoryvision.probe_backup readiness --file $file --reference $reference
```

Sign in as the diagnostics administrator. Type **CHECK** only after
confirming the prerequisites. Enter the independently recorded fingerprint
and the recovery key at the prompts. The command checks available storage,
the portable contents, the source journal, seals, complete event history,
account roles and archived activity. It requires a nonempty exact match.
An older prefix may suffice for ordinary verification but cannot establish
a current recovery point. If the check fails, keep all copies and stop.
Do not reset the log. A supervisor's recorded review can itself make a
previous snapshot out of date.

To test reconstruction, use an additional private scratch directory on
a local volume with room for an entire temporary station. Keep it separate
from the paths above. Run in a fresh, single-threaded maintenance process.

```powershell
& $python -I -m factoryvision.probe_backup readiness --file $file --reference $reference --scratch 'G:/Private/Drill'
```

Type **DRILL** to authorize temporary reconstruction. The process redirects
only its own temporary profile, archive and log locations. It uses the
replacement procedure through full readback, with a disposable password.
It never publishes a login marker, starts a worker or replays requests.
The temporary tree is removed before the final comparison. If interrupted,
protect any remaining private files and never launch the unfinished copy.
A pass tests reconstruction on this host. A real cutover still requires
retirement, an authorized new password and the separate procedure below.

On success the original workspace receives a local, Windows-profile-protected
status record for **Demo → Capture diagnostics → Recovery readiness**. The
readiness check does not create, retire or select a backup. A check without a
drill preserves a previous pass only for the same file fingerprint. A failed
check cannot renew a previous pass. Check timestamps and keep the latest
independent record outside this station. This status cannot detect rollback
of all local records together or prove that a file remains in custody.

### Restore a retired station

Proceed only after the owner has taken the old station out of service,
reconciled later activity and selected the latest confirmed snapshot.
If the key, latest receipt or any later work is uncertain, stop. The file
alone cannot authorize a second active station or prove that no work
followed the backup. Preserve all original evidence.

Use a new private workspace path that **does not exist** under an existing
durable local parent. Use the replacement Windows profile. Provide separate,
new, empty, access-restricted audit and archive folders as applicable.
Keep all these locations separate from the backup and retained copy. Use
the audit setting exactly when the snapshot has an independent log. Set
the archive folder if the snapshot has archives. The example uses both.
Leave `FACTORYVISION_PROBE_REFERENCE_DIR` unset.

```powershell
$env:FACTORYVISION_PROBE_REQUIRE_LOGIN = '1'
$env:FACTORYVISION_PROBE_AUDIT_DIR = 'D:/Private/NewAudit'
$env:FACTORYVISION_PROBE_ARCHIVE_DIR = 'D:/Private/NewArchives'
$station = 'D:/Stations/Replacement'
& $python -I -m factoryvision.probe_backup restore --file $file --station $station
```

Check the summary again. Type **RESTORE**, a space and the first 12
characters of the confirmed fingerprint. Choose a new, unique password
for the original administrator ID. No old credentials are imported.
Wait for **Restored and verified** before launching from the new folder
with the same environment settings.

```powershell
Set-Location -LiteralPath $station
& $python -I -m factoryvision.app
```

1. In Demo, check **Restored station**, the backup ID prefix, restoration
   time in UTC and imported count. Only the original administrator ID is
   active. Use **Replace access** to reauthorize a supervisor first. Confirm
   each person's identity before issuing fresh credentials. Keep previously
   disabled users disabled. Never assign an old ID to another person.
2. Check the timeline, archived segments and last slot with the supervisor.
   Use **Review local log** or **Verify history** as appropriate. Imported
   requests keep their slot numbers and are never resubmitted. The 64-slot
   limit remains. Check the remaining review capacity before resuming.
3. Preserve the original events and reference separately. The replacement
   binds a new local log to new file identities. Its imported event prefix
   represents earlier activity. It cannot be used as original evidence.
   Establish a fresh retained copy and backup for the replacement.

An interrupted operation can leave a partial output. Never overwrite or
repair it manually. A pending sign-in marker keeps an incomplete replacement
locked. Keep every file, investigate with the owner and only retry with an
unused destination after confirming the state. If the last message was lost,
check for an already activated station before any further restore. No restore
can recover operations after the selected snapshot. See [trust and recovery limits](../../SECURITY.md).

## Caller permissions

One journal belongs to one trusted owner. Every listener issues independent
bearer credentials for its effective permissions. Only the local Python
owner can select the journal and grant permissions.
A journal ID grants no HTTP access. The interface binds only to `127.0.0.1` on
an OS-selected port.

| Credential from the owner endpoint | Accepted requests | Issued when |
|---|---|---|
| `token` | Read the list or one slot with GET | Every launch |
| `submit_token` | POST a condition or its authorized frame | A write scope is effective |
| `cancel_token` | POST to the cancellation route | A write scope is effective |

Use `endpoint.read_only()` for a status client. Its action fields are
`None`. A submit or cancellation request returns the corresponding record
when authorized. A matching repeat can return an earlier result. Neither
action credential grants GET access. A valid credential for a different
operation receives 403 before the service looks up a slot.

Each credential lasts at most 120 seconds from issue on a monotonic clock.
Requests never extend it. The listener checks the grant with the headers
and rechecks its lifetime after receiving the body. Closing the context
revokes all grants before listener shutdown. A new listener always issues
fresh credentials. A request already admitted remains subject to normal
cancellation and accounting. If a grant expires, close the context and open
a status-only listener to verify the original slot before considering new work.

Workbench listeners require an explicit `probe_service.Scope`. Opening and refreshing
grant only GET requests. Run grants the same reads plus submission of the
selected condition at the next slot, or the five fixed conditions at the next
five slots in order. Only those slots can be cancelled. Within the sequence,
each later submission requires success of the preceding slot. A stale starting
slot reduces access to reads before credentials are issued. If a prior
request is unknown or interrupted, or worker cleanup remains uncertain at
launch, even an explicit standalone owner receives only the read credential.
Keep the original log for reconciliation.
These limits are enforced in the supervisor even if UI controls are bypassed.

Only a trusted standalone Python owner may explicitly request
`serve(path, identity, standalone_owner=True)` for the original broad
JSON submission and cancellation rights on its two-file journal. This is
used to check repeat submissions after restart. It cannot be combined with
a scope or checkpoint and grants no frame route. Prefer an exact scope.

## Request contract

| Method and route | Input | Effect |
|---|---|---|
| `POST /v1/probes` | Exactly `slot` and `condition` in a UTF-8 JSON object | Claim a new slot or return the existing record for the same operation. |
| `POST /v1/probes/{slot}/frames/{condition}` | Exact built-in PNG, `image/png`, 1–2,048 bytes | Submit only the authorized frame. |
| `GET /v1/probes` | Empty body | Read up to 64 records in slot order, including active work, without dispatch. |
| `GET /v1/probes/{slot}` | Empty body | Read the current state without dispatch. |
| `POST /v1/probes/{slot}/cancel` | Empty body | Request cancellation or return the existing terminal record. |

Slots are integers 1 through 64, one lifetime reservation each. Conditions are
`reference`, `dim`, `bright`, `defocus` and `horizontal_motion`. There is no queue
of accepted work. Duplicates are checked before capacity. An occupied worker
rejects a different new slot without reserving it. Only a successful completion
returns mean luma and RMS edge contrast. Every response reports synthetic origin
and no inference. Inspect the JSON state even when HTTP returns 200.

| Response | Meaning |
|---|---|
| 202 | Reserved, dispatched or cancelling. Poll the same slot. |
| 200 | List snapshot or a terminal record, including failed, cancelled, timed out or uncertain states. |
| 400, 408, 413, 431 | Invalid request, read deadline, body limit or header limit. |
| 401 | Missing, invalid, expired or revoked credential. No record lookup. |
| 403 | Windows caller verification failed, the grant lacks the requested permission, or the slot, condition or order falls outside the scope. |
| 404 | No reservation at this slot in the open journal. |
| 409 | Existing slot bound to another condition. |
| 429 | Worker occupied. No new reservation. |
| 503 | Storage unavailable or owner reconciliation required. Stop submitting. |

The handler serves one HTTP/1.1 request per connection. It takes at most 4,096
bytes through the header terminator and 128 bytes of JSON or 2,048 bytes
on the frame route, with a two-second read deadline. Use the exact numeric host and assigned port, one Authorization
header, a decimal Content-Length and the matching media type for each body.
Origin, transfer encodings, compressed requests, duplicate JSON keys, extra
fields and query strings are rejected. The API accepts no direct browser integration.

## Resource limits

| Resource | Limit | When the limit is reached |
|---|---|---|
| Local API listeners | Two per application process | A third `serve` raises `Refused("busy")` before opening the journal or binding a socket. |
| Accepted work | One synthetic worker across all supervisors in the process | Another new request receives HTTP 429. No slot is reserved or queued. |
| Request read | Two seconds for headers and body together | The handler checks again after the last read. A valid request reaching the deadline gets HTTP 408 before dispatch. |
| Execution | Five seconds per accepted slot | A confirmed timeout consumes that slot and publishes no readings. |
| Worker memory | 256 MiB process and job commit limits | The existing Windows job limits apply to the child. |

Two listeners allow another owner to read a different journal while a
measurement runs. Each journal still has one exclusive owner. Status,
matching repeats and authorized cancellation use the existing record
without a new worker. The Demo client still permits one action at a time.
The application does not queue checks. Socket backlog and synchronous
operating system calls can add latency. Separate processes have independent
budgets. The memory limits exclude the host application.

The supervisor starts one monotonic deadline before saving the reservation.
Startup, frame preparation inside the worker service, dispatch accounting
and reading and validating the reply all use the same deadline. A slow
reservation can end in `timed_out` before any thread starts. A committed
dispatch flag remains set even if time runs out before resume. The service
discards a late measurement. It waits for cleanup and the final journal
write before admitting another slot. Those steps and HTTP delivery can
extend elapsed time beyond five seconds.

When cleanup cannot be confirmed, new work across journals receives HTTP
503 in that process. Read the original logs, preserve the files and have
the owner confirm termination and reconcile outstanding work. There is no
automatic reset. An uncertain reply with confirmed cleanup blocks the
affected journal through its own `unknown` record. The process-wide stop
does not persist across restarts. The journal's uncertain record does.

## Execution and interruption

1. A single supervisor holds an exclusive SQLite connection. A transaction
   reserves the slot before creating the worker. All slots count against the
   budget even if they are cancelled, fail or time out.
2. The worker starts suspended in its own Windows Job Object. The host verifies
   the limits and membership. It commits `dispatch_possible=true` before resume.
   This flag means execution could have started. It never proves completion.
3. Before dispatch, cancellation prevents the charge. After dispatch, cancellation
   keeps the charge. The supervisor serializes the final result with cancellation.
   A cancellation accepted first discards a late result. Terminal records never
   change. The worker must exit, its job must be empty and handles must close
   before another slot can start.
4. The [execution budget](#resource-limits) includes the reservation.
   The worker's only reply is two finite, bounded doubles. Cleanup has
   separate bounded waits in the [Windows harness](windows-isolation-v1.md).
   These limits do not bound total HTTP latency or supply a security sandbox.
5. On restart, an outstanding reservation, dispatch or cancellation becomes
   `interrupted`. An inconclusive worker outcome or cleanup can yield `unknown`.
   Both block new slots. Status and matching submissions still expose the existing
   record when the store is intact. There is no automatic replay or reset.

The process launch uses the Windows
[job list attribute](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute)
to associate the new process at creation. The supervisor owns the job handle
with [kill on close](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects).
Only two pipe handles enter the child. No API token, user environment or
journal path is part of the launch arguments.

## Workbench recovery

Only the first explicit run in an empty, unregistered workspace creates
these private records. The first four paths are relative to the application root.

| Location | Role |
|---|---|
| `.factoryvision/diagnostics/checks.sqlite3` | Original requests and confirmed scalar results |
| `.factoryvision/diagnostics/checks.sqlite3-guard` | Local digest |
| `.factoryvision/diagnostics/owner.id` | Journal identity |
| `.factoryvision-recovery/checks.sqlite3-seal` | Separate 32-byte digest outside the log tree |
| `%LOCALAPPDATA%/FactoryVision/ProbeContinuity/v1/<path hash>/checks.sqlite3-anchor` | 32-byte Windows profile receipt |

Each digest binds the journal identity, normalized database location,
file identities of the database and three digest files, and ordered records.
Each transition verifies the current digests and flushes the profile receipt,
the separate workspace digest and the local guard in that order before
committing SQLite. A reservation must complete before worker creation.
Dispatch must be recorded before worker resume. A crash between writes may
make the log unavailable. This deliberately prevents automatic replay.

1. For a busy session, wait for the other action to finish and **Refresh log**.
   A lost HTTP response also calls for refresh, never a repeated submission.
2. On a storage failure, stop. Keep the existing files, including SQLite
   sidecars, and confirm the worker is no longer active. Do not copy a digest
   over another, delete a folder, create a new log or retry an uncertain slot.
3. If the owner knows the exact originals were temporarily moved and no work
   occurred in the meantime, return them unchanged with the same file identities.
   Refresh reads the records. Verify the last known request and slot count before
   any new run. Unverified restores, missing records, `unknown` and `interrupted`
   outcomes require owner reconciliation. This interface cannot override them.
4. Earlier intact Demo logs with only a local guard or with a guard and
   workspace digest open for viewing only if their original binding verifies.
   No automatic enrollment or upgrade assumes they are complete.

For permanent station loss, a previously prepared and independently
verified [offline backup](#offline-backup-and-station-replacement) provides
a separate owner-controlled replacement procedure for enrolled diagnostics.

### Review a lost reply

Stay in the same **Demo → Capture diagnostics** panel. Note the request
number, pattern and the last confirmed state. Use **Refresh log** after
the listener closes. It requests status only. When the original owner
has disappeared, reopening can record the existing transition from an
active state to `interrupted`. No new slot is allocated.

| Evidence in the original workspace | Owner action |
|---|---|
| Busy or another session changed the log | Wait for that action to finish and refresh. Check the slot count and original condition. |
| Lost reply, then **Log verified** | Check the exact slot and its terminal status. Only a successful measurement has readings. The prior sequence ended. |
| No reservation witnessed, even if a later record looks identical | Keep the panel open and the files intact. Treat the action as unresolved. Do not repeat it or infer it never ran. |
| `interrupted`, `unknown` or uncertain worker cleanup | Stop new work. Confirm termination with the local owner and compare the last known request against the original records. No reset or override is provided. |
| Missing, earlier or inconsistent records | Follow [Workbench recovery](#workbench-recovery). Do not reconstruct a digest, substitute a copy or create a new workspace to continue. |

When the submit reply is lost, the Demo client tries one bounded status
GET for that slot **before** releasing the exclusive listener. It uses
the existing read permission. If polling or cancellation loses the reply,
the last acknowledged reservation already supplies that evidence. An
explicit busy or reconciliation refusal requires no extra lookup.
The follow-up never submits, cancels or resumes the sequence.

A manual refresh checks journal identity, file continuity and the observed
record. A terminal record must match exactly. A previously active record
must preserve its condition and any dispatch charge. An accepted cancellation
can only end cancelled or uncertain with the same charge. A contradiction
blocks the view. If the original listener never observed a reservation,
even the same condition at the expected slot could belong to a later
owner. In that case the refreshed panel stays blocked.

The target survives repeated refreshes, including a busy or unavailable
log, within this panel. Leaving the panel or losing the session discards
this association. A fresh session can inspect journal records but cannot
recover that missing evidence. Never use navigation or restart as proof
that a request did not execute. Journal blocks survive independently.
No review export, recovery credential or additional persistent record is
created. Timings and comparisons remain unavailable for recovered requests.

### Continuity across sessions

While the application stays open, it remembers the latest verified state for
each observed workbench location across tabs.

On reopen, all disk checks must pass. Before recovering an interrupted
request, the service compares the previously known number of ordered slots
and their digest, including journal and file identities. Additional slots
are allowed only after an unchanged prefix. Missing slots, changed outcomes,
a different journal in the same location or loss of both folders block
work. This includes a committed transition whose HTTP reply never arrived.
The same recovery instructions apply. Returning the exact originals and
refreshing never resubmits a request. Older journals stay read-only.

The process remembers at most 128 distinct retained locations with a hashed path,
slot count and digest per location. At that limit it refuses new locations
without evicting earlier evidence. This does not change the 64 slots per log.
This additional check covers only history the process observed at that path.
The [disposable checks](stability.md#disposable-journals-and-interrupted-cycles)
have one separate reservation for a fresh, runner-owned journal. A submitted
path, temporary-looking name or missing file cannot opt into that lifecycle.

### Continuity after restart

The workbench looks up a Windows profile receipt by the SHA-256 hash of
the normalized absolute database path. It requires a local, absolute
`LOCALAPPDATA` directory and a receipt location outside the application
root. The file contains just the digest. It holds no images, measurements,
tokens or plaintext paths. Opening an unused location and refreshing it
create no files. The first **Run checks** creates the receipt exclusively.

With the same launch path and profile, a current receipt survives an
application restart and can expose a rollback of both workspace folders.
If both folders vanish but the profile registration remains, the workbench
refuses to create a replacement. A missing, copied or inconsistent receipt
cannot turn a new log into a writable older log. Follow the [recovery steps](#workbench-recovery)
on any mismatch. The receipt cannot reconstruct readings.

The receipt shares the local user's trust boundary. Complete loss of all
locations or a matching rollback in place can go undetected after restart.
Changing profile or launch path can also hide earlier work. A blank screen
never establishes that prior work did not run. The standalone example
below does not use a profile receipt.

## Independent activity log

For a **new synthetic Demo workspace only**, the owner can keep a separate
event history outside both the workspace and Windows profile. This is
optional. Without configuration the existing local mode stays in effect.
An existing journal cannot be enrolled retroactively.

### Prepare once

Choose a dedicated, existing, private directory on stable local storage,
preferably a separate drive retained independently of the workstation.
Use an absolute path outside the launch root, `USERPROFILE` and
`LOCALAPPDATA`. Avoid synced folders. Network paths and redirected
directories are rejected. The following PowerShell example uses an
illustrative path. Replace it with the original location you control.
From the intended application root, in the activated environment, run

```powershell
$env:FACTORYVISION_PROBE_AUDIT_DIR = 'D:\FactoryVisionAudit\LineA'
python -m factoryvision.probe_audit prepare
```

Preparation exclusively creates `probe-events-v1.fva`. Confirm that the
result has `"bound": false` and `"event_count": 0`. On error, stop.
Do not repeat preparation to replace missing evidence. With that variable
still set in the same shell, start the application from the same directory.

```powershell
python -m streamlit run src/factoryvision/app/ui.py --server.address=127.0.0.1
```

In **Demo → Capture diagnostics**, check for **Prepared** before the
first **Run checks**. Opening or refreshing never enrolls a log. The
first run binds the file to the journal. Keep the same environment setting,
directory and launch root for subsequent sessions. The setting is local
to the shell. A new shell needs the same setting, without another prepare.

### Review after an interruption

Stop submitting. Preserve the external file, both workspace trees and the
profile receipt. If you have the original workspace and profile, use
[read-only verification](#verify-the-original-workspace) before refreshing
Demo. With the original variable set, you can still inspect the external
file alone if the workspace or original profile is unavailable.

```powershell
python -m factoryvision.probe_audit inspect
```

A successful read lists ordered events with sequence, slot, synthetic
pattern, intended state and possible dispatch. It validates the local file
structure and chain only. The output always reports `"workspace_verified": false`.
Compare the original slot, condition and latest state against **Request log**
if available. A final event can precede a failed local commit. A recorded
dispatch intent does not prove execution. The command never authorizes
a retry, restores results or overwrites either side. An unavailable file
returns a fixed error and exit code 2. On any disagreement follow the
[owner procedure](#review-a-lost-reply).

### Verify the original workspace

Use this check for synthetic Demo journals enrolled in the independent
activity log. Close the active listener first. Keep the original Windows
profile, application launch directory and `FACTORYVISION_PROBE_AUDIT_DIR`
setting. In the app, select [Demo → Verify history](../model-catalog-demo.md#verify-history)
before opening diagnostics, or use the same action in the idle panel.
Verification does not start a listener. Opening or refreshing diagnostics
can record an interruption. If a separate session is active, wait for it
to finish before verifying again.

For the equivalent JSON result, run the command from the original directory
in the activated environment.

```powershell
python -m factoryvision.probe_audit verify
$LASTEXITCODE
```

| Exit | JSON status | Interpretation and owner action |
|---|---|---|
| 0 | `consistent` | All copies agree and there is no unfinished slot. Check the latest intended state. A failed, cancelled or timed-out result is still possible. An enrolled empty journal has a null last event. |
| 3 | `unresolved` | The copies agree on a reservation, dispatch, cancellation in progress, unknown outcome or interruption. Preserve the originals, confirm worker termination separately and reconcile with the owner. Never repeat the request. |
| 2 | `unverified` | No verified snapshot. Stop and keep every original file. No partial counts or event details are returned. |

For exit 2, `busy` means the database is locked or the Demo client is in use. Wait for the active
owner to finish. For `sidecar_present`, preserve the SQLite journal, WAL or
shared-memory files in place. Check for an active owner or interrupted
write. Never delete those files to make verification pass.
`audit_unavailable` means the external configuration or history could
not be verified. `evidence_unavailable` covers missing, inconsistent or
unreadable workspace evidence. Confirm the original locations and use
`inspect` for the surviving external history. Do not prepare a new file.

The JSON schema `synthetic-probe-verification-v1` returns
`workspace_verified: true` only for exits 0 and 3. These reports include
`slot_count`, `event_count` and `last_event` with the same fields as
`inspect`. No readings, paths, digests, credentials or account identifiers
are returned. All reports have `retry_authorized: false`. Agreement cannot
confirm a dispatch, reconstruct an unobserved reply, prove worker termination
or override an existing block.

The panel distinguishes a prepared, unused file (**No history yet**) from an
enrolled empty journal (**History consistent**, zero requests). The former
still returns exit 2 with `evidence_unavailable` in the v1 CLI. Without an
independent log setting, the button is disabled. Neither interface enrolls
existing records or accepts a path from the browser.

In shared mode the [account activity](#account-activity) record goes to the
separate account database. For the request journal itself, both interfaces
use a [read-only SQLite connection](https://sqlite.org/uri.html)
and keep a [read transaction](https://sqlite.org/lang_transaction.html)
open during comparison. The verifier accepts a rollback-mode database up to 1 MiB.
It refuses sidecars and [WAL format](https://sqlite.org/fileformat2.html)
before connecting. The check compares the original binding, the event chain,
each intermediate state digest, all final rows, the guard, workspace seal
and profile receipt. It never writes a recovery event, starts a listener,
issues credentials, repairs a file or provisions another journal.
A fresh process cannot identify a coordinated rollback of all copies.
The result describes the checked snapshot only.

### Compare with a retained copy

Use this check when the owner kept a separate, earlier copy of
`probe-events-v1.fva`. A coordinated restore of the workspace, profile
receipt and live event file can look consistent to a fresh process. A
surviving copy can reveal the loss of events that it already contained.

#### Retain a copy

1. Stop submissions and close the listener. From the original application
   root, [verify the live history](#verify-the-original-workspace) with the
   original Windows profile and audit directory. For a routine snapshot,
   require a consistent result with at least one event. Preserve any
   interrupted evidence for owner review.
2. While the files remain idle, the owner can copy the **entire original
   binary file** to a new private directory on separately retained local
   storage. Keep its name. Use a distinct directory for each snapshot.
   Never replace the live file or an earlier copy. The JSON from `inspect`
   or `verify` cannot serve as this copy.
3. Check the copy against the original while still idle. Expect an exact
   match and check the number of events. Keep a separate record of which
   copy is trusted and the expected count. Retain the copy offline or
   under separate control between checks. The application never creates,
   updates or selects the newest copy for you.

#### Run the comparison

Use an absolute local path outside the launch root, `USERPROFILE`,
`LOCALAPPDATA` and the live audit directory. Keep the two log directories
separate, without nesting. Network paths, reparse points, hard links and
the live file itself are refused. Use a dedicated shell with the original
project environment and launch directory. Replace the illustrative paths
with the actual locations.

```powershell
$env:FACTORYVISION_PROBE_AUDIT_DIR = 'D:\FactoryVisionAudit\LineA'
$env:FACTORYVISION_PROBE_REFERENCE_DIR = 'E:\Retained\LineA\Review01'
python -m factoryvision.probe_audit compare
$LASTEXITCODE
```

Alternatively launch the [Demo comparison](../model-catalog-demo.md#compare-history)
from the same shell. The original CLI `verify` checks the live files alone,
even when a copy is configured. Only `compare` requires the retained copy.
The result uses `synthetic-probe-comparison-v1` with the verification fields
and exit codes above. A successful comparison includes `reference_event_count`
and `comparison`.

| Result | Meaning |
|---|---|
| `exact` | All live history bytes match the copy. |
| `extended` | The live history starts with the entire copy. Subtract `reference_event_count` from `event_count` for the number of later events outside its coverage. |
| Exit 3 | Even a matching copy leaves an unresolved request unresolved. Check termination separately. Do not retry. |
| Exit 2, `reference_mismatch` | The live history is shorter or differs. A different or damaged copy is also possible. Preserve both versions for owner review. |
| Exit 2, `reference_unavailable` | Check the copy location and file. A missing, incomplete, unbound, empty or oversized copy cannot establish agreement. |

Other verification errors also stop the comparison. Exit 2 returns no counts
or event details. Never infer that a missing request can be repeated.
The comparison checks the original binding and every complete event in
order under the same SQLite read transaction. It accepts a maximum of
18,058 bytes and 256 events. It checks the copy as saved bytes, without
using its new file identity as the live binding.

A match only covers the supplied bytes. It cannot establish who kept the
copy, prove its age or detect events missing from both versions. A copy
shortened at a valid event boundary can look like an earlier snapshot.
If the expected count differs or custody is uncertain, stop for review.
No comparison result permits a repair, replay or reset.

### Storage and failure behavior

The 68-byte header binds the launch root and original file location and
identity by digest. Each 70-byte entry contains a sequence number, fixed
codes, dispatch flag, state digest and a SHA-256 chain link. The initial
binding and at most four transitions per slot cap the file at 18,058 bytes.
No pixels, numerical readings, cleartext paths, credentials, operator names
or timestamps are written. Order is local to this one journal.

The exclusive owner verifies the previous bytes, appends the new intent,
flushes it, checks the bytes again, then writes the resulting chain head to
the profile receipt, workspace digest and guard before SQLite commits.
An unfinished write, a missing or copied file, a changed prefix or a
different final digest blocks new work. Opening an intact interrupted log
may append an `interrupted` transition. Repeated status reads and a lost
HTTP reply alone add no events.

At the same configured location a surviving log detects joint loss or
rollback of the workspace and profile across restart. Disabling configuration
cannot unlock an intact enrolled journal. If the workspace, profile and
configuration all disappear, a fresh process may see an unused location.
All copies remain under the local account. A coordinated rollback of every
copy, deliberate rewriting, independent custody and physical disk isolation
are outside this check. There is no remote service or automatic reset.

## Recovery limits and next decision

For the standalone two-file example, the `.sqlite3-guard` companion records a digest of the journal ID, both local
file identities and the ordered records. Each update flushes the companion
before committing SQLite. A crash between writes can deliberately block the
next open. Missing files, mismatched contents, a copied pair, an incompatible
schema or a competing owner cannot silently provision a replacement.

Preserve both files and the original identity on uncertainty. Stop, confirm
worker termination and reconcile the original request records with the owner.
A complete rollback of both files in place can restore the same identities and
contents. This local digest cannot detect that event or malicious editing. An
absent record in a restored store never authorizes another execution. There is
no independent authority for recovery in this prototype.

This is a test interface for one trusted local user. The
[Windows checks](#windows-caller-verification) restrict HTTP callers to
the application process. They leave the UI and filesystem under the local
user's control. Slow clients can still delay the serial listener.
Do not forward or expose the port. Python documents the
[limits of its HTTP handler](https://docs.python.org/3.14/library/http.server.html).
Before any real input route, review local identity and token handoff, retention,
an independent recovery authority, resource limits and a separate model
execution decision. The 5F eligibility gates remain in force.
