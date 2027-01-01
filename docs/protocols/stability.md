# Performance and stability testing

This is a local engineering check of synthetic diagnostic requests on Windows.
It reuses the [6A.20 caller, worker and journal](inference-rehearsal-v1.md)
and [5D statistics](../milestone-5d-integration.md). There are no images
to supply and no trained model, GPU, camera, production listener or line
connection. Do not treat the results as inspection speed or acceptance evidence.

## Review a plan

In **Demo → Performance & Stability Testing** choose **Review a test plan**.
No plan runs in the UI. Before a timed run, agree on the station, maintenance
window, profile, budgets and person responsible for any interrupted work.
Use an idle development station. The following limits are proposed software
checks. They have no production approval.

| Profile | Scheduled work | Cancellation slots |
|---|---|---|
| `check` | Six starts at 10 s intervals within a 1 minute window | 3 |
| `session` | Sixty starts at 30 s intervals within a 30 minute window | 3, 9, 15, 21, 27, 33, 39, 45, 51, 57 |

The first slot starts immediately. A clean run ends after the final check,
without an extra wait. Setup, closing, recovery and temporary file removal
count against each slot. Operating system delays can extend wall time.
A missed start or failure stops the sequence. No new slot compensates for
a missed or interrupted one.

| Reading | Limit and interpretation |
|---|---|
| Start delay | At most 1,000 ms from the planned offset. Starts use the same monotonic clock throughout. |
| Worker | Single synthetic reference frame and fixed program. Existing 5 s window, 256 MiB process and job commit limits and 2 s user CPU limit apply. |
| Request | From submission through the observed terminal status, including polling. Each reply must arrive within 12 s. Completed measurement p95 must be at most 5,000 ms. |
| Cancellation | At most 2,000 ms from requesting cancellation to observing cancelled state. A completed request winning the race cannot count as a cancellation. |
| Recovery | At most 2,000 ms from reopening through reading the same final state. The original owner closes first. Both submit and cancel credentials must be absent on the new channel. |
| Host memory | Sample the controller's Windows working set after each cycle. Stop when growth above the first sample exceeds 32 MiB. This is separate from the observed peak worker job commit. |
| Failures | Zero allowed. An uncertain cleanup takes precedence over an earlier timeout or interruption. Reconcile locally before starting another run. |

## Run only the agreed plan

Use the [pinned development environment](../development.md) or an isolated
installation. In PowerShell, print the plan without starting a worker or
opening a port. Use `session` instead of `check` to review the longer plan.

```powershell
.venv-31410/Scripts/python.exe -I -B -m factoryvision.stability check
```

Compare the digest in the UI and command output, the diagnostic policy,
intervals, cancellation slots and limits. Retain the agreed plan separately.
For an agreed run use the exact profile and reviewed fingerprint. Run in a
dedicated process. The following example creates a new local file in the
temporary directory. It does not replace an earlier report.

```powershell
$digest = Read-Host "Reviewed plan SHA-256"
$file = Join-Path ([IO.Path]::GetTempPath()) ("fv-stability-" + [guid]::NewGuid().ToString("N") + ".json")
$raw = & .venv-31410/Scripts/python.exe -I -B -m factoryvision.stability check --approved-plan $digest
$status = $LASTEXITCODE
if ($status -in 0,1 -and $raw) {
    $raw | Out-File -LiteralPath $file -Encoding ascii -NoClobber
    Write-Output $file
}
Write-Output $status
```

Code 0 means the supplied limits held. Code 1 means stopped or over budget.
Code 2 means the check was unavailable or the command was invalid. A digest
binds the profile, worker policy and selected test sources. It neither grants
permission nor authenticates the machine or person. A mismatch prevents
dispatch. The program fingerprint covers the runner, report validation,
statistics, diagnostic transport, caller checks, accounts, job control,
input handling and journal sources listed in `inference/stability.py`.
It excludes the host, Python interpreter, dependencies and wider installation.
Record those separately for a meaningful comparison.

## Read the result

Choose **Read a local report** as the local owner or a signed-in inspection
supervisor. Supply only the original compact ASCII JSON, up to 48 KiB, with
at most one trailing line ending. The UI recalculates metrics and checks the
current plan, slot order, cancellation positions and hard limits. A changed
summary, stale plan, unknown field or impossible sequence fails the check.
A matching file can still be fabricated. Retain independent custody of real
observations.

Each cycle uses disposable diagnostic accounts and a fresh journal.
The duplicate submission after a terminal state must return the original
result. A new read-only channel checks that same result. This checks a
clean reopen in one process. It does not establish crash or power-loss
recovery. The schedule exercises repeated cold launches, not concurrent
throughput. No tokens, request identifiers, paths, frames or credentials
belong in the report.

Verified cycles include cancellations. Distribution statistics exclude
cancellations and unverified attempts. The 5D percentile interpolates
between adjacent ordered observations. Median change compares equally sized
first and last halves, omitting the middle observation for an odd count.
On a stop the report shows the verified prefix and the stop reason. A
limit violation in an otherwise verified cycle includes that last cycle.
Missing values stay unavailable. A trend in a short session cannot establish
a memory leak or an improvement. The longer session and production limits
require their own review.

## Disposable journals and interrupted cycles

Each cycle creates its own accounts and journal. The two built-in checks share
one temporary reservation per process, separate from the
[128 retained locations](local-probe-api-v1.md#continuity-across-sessions). Only the runner
can create that reservation. A caller-supplied workspace keeps the ordinary
continuity rules regardless of its name or location. The same digest checks
cover the first request, duplicate reply, cancellation and status-only reopen.

After the last listener closes and the accounts log out, the runner checks
the original directory and file identities, verifies the sealed terminal
record and removes only the expected files and empty directories. It releases
the temporary reservation and its account registration after confirming the
directory is gone. It never evicts an older retained location.

If the cycle fails during execution, recovery or disposal, stop. A retained
reservation blocks another disposable cycle in that process. A failure during
removal can leave only part of the tree. Treat a cleanup warning as unresolved
even if the worker has already stopped. Ask the station owner to match the run
time and Windows account to the private `fv-rehearsal-` directory under the
local temporary folder. Preserve remaining files locally, including account
data and seals. Never publish them or delete directories by prefix. Check
worker termination and reconcile the incident before a new approved run.
The CLI discards its temporary login grants and receipt. It cannot resume
that request. A process restart alone does not resolve an interruption.

The program fingerprint changes with this implementation. Keep earlier plans
and reports with their matching build. Review a new plan before a timed run.

## Ελληνικά

Στην **Επίδειξη → Έλεγχοι απόδοσης και σταθερότητας** μπορείς να δοκιμάσεις
τέσσερα συνθετικά παραδείγματα ή να ελέγξεις το σχέδιο. Η οθόνη δεν εκκινεί
δοκιμή. Πριν από χρονομετρημένη εκτέλεση συμφώνησε τη διάρκεια, τον φόρτο,
τα όρια και τον υπεύθυνο της δοκιμής. Σύγκρινε το αποτύπωμα SHA-256.
Ο τοπικός ιδιοκτήτης ή ο επόπτης μπορεί να ανοίξει την αρχική αναφορά JSON.
Ο χρόνος αφορά συνθετικά αιτήματα. Δεν μετρά ταχύτητα μοντέλου AI.
Σε διακοπή έλεγξε πρώτα την αιτία. Μην επανεκκινήσεις τη διαδικασία αν δεν
έχει επιβεβαιωθεί ο τερματισμός της προηγούμενης εργασίας.

Οι προσωρινοί κύκλοι μοιράζονται μία χωριστή θέση. Οι 128 θέσεις για
ιστορικά που πρέπει να διατηρηθούν εξακολουθούν να προστατεύονται.
Αν η απομάκρυνση του προσωρινού φακέλου δεν επιβεβαιωθεί, κράτησε τα
αρχεία τοπικά για τον υπεύθυνο του σταθμού. Μην τα κοινοποιήσεις και
μην επαναλάβεις το αίτημα. Η επανεκκίνηση της εφαρμογής από μόνη της
δεν επιβεβαιώνει ότι η προηγούμενη εργασία έκλεισε με ασφάλεια.
