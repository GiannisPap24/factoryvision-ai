# Station maintenance and incident handover

Use a trusted Windows AMD64 CPython 3.14.10 app installation, a private
local working directory and a private local temporary directory. The
commands below are offline. Run them with a quiescent installation. Keep
the previous installation, its verified backup and independent receipts
under separate custody.

| Goal | Command after `python -I -B -m factoryvision.maintenance` |
|---|---|
| Compare two reviewed wheel copies | `compare --previous $OldSha --candidate $NewSha` |
| Exercise seven update and rollback cases | `update-drill --previous $OldSha --candidate $NewSha` |
| Check the installed side of the pair | `verify --previous $OldSha --candidate $NewSha --target candidate` |
| Review one series of operating windows | `health --expected $ApprovedBaselineId` |
| Prepare a minimal incident handover | Add `--brief el` or `--brief en` to the health command |
| Test a sender stopping abruptly | `restart` |
| Inspect five stops of the supervisor itself | `supervisor` |
| Compare installed metadata and accompanying notices | `notices` |
| Compare the latest proposal with its receipts | `custody --expected $Version --parent $Parent` |

Exit 0 means the specific check completed with its expected outcome.
Exit 2 means the result needs attention, input was invalid or the check
was unavailable. Read the status even on success. A successful drill
includes cases that deliberately end in a hold. There is no live update,
equipment connection, data access grant or release decision.

## In the app

Open the [Station Health Center](../interface.md#station-health-center)
for the tools available to your role. Keep the approved reference separate
from the machine under review. Work only on a trusted local station.

| Tool | Procedure |
|---|---|
| Status | Enter the independently approved station baseline ID and verify it. Resolve mismatches before handover. Review the backup checklist with the custodian. |
| Operations | Supply consecutive aggregate windows (JSON up to 48 KiB) and compare with the reference from Status. Check the first affected window for each issue. Use the incident checklist for manual follow-up. |
| Releases | Select the two unmodified wheels (up to 8 MiB each in the app) and enter both independent file digests. Compare before choosing a rehearsal or verifying the expected installed side. Identical builds and protected changes stop the rehearsal. |
| Recovery status | As administrator, check the isolated inspection destination. The owner can practice with examples. For interrupted or older restores use the [offline comparison](inspection-backup-v1.md#check-a-destination-after-an-interruption). |
| Recovery tests | Run the four simulated handoffs or explicitly start the three interrupted sender cases. The supervisor process stays active. Follow up ambiguous outcomes manually. |
| Data custody | Select the authorized canonical manifest JSON (up to 512 KiB). Supply the approved version ID and the parent ID after revision one. Confirm permission for this file. Recheck after a file change or new UTC day. |

The file chooser may show the transport limit for JSON. The smaller
limits above apply during validation. Select files only after obtaining
permission. Uploaded files reach the local app before the check runs.
The custody confirmation is a reminder and cannot grant permission.
Use the command line for larger eligible wheels. Never split the input
or relax a package check to fit the interface.

## 6C runtime packages and notices

Choose **Releases → Check runtime packages** or run the local command
below. No wheel uploads, directory arguments or network access are needed.

```powershell
python -I -B -m factoryvision.maintenance notices
```

The reference comes from a clean installation of the locked Windows AMD64
CPython 3.14.10 app extra. It contains 49 dependencies and 166 accompanying
files. For each expected distribution the check compares its directory
version and a digest over its `METADATA` file and scoped notices.
[Scope and reference maintenance](../licensing.md#runtime-inventory-reference)
describe what is included.

| Result | Follow-up |
|---|---|
| `INVENTORY_MATCH` (exit 0) | The compared files match. Read any `no_notice` entries. Streamlit 1.66.1 has no separate notice in this inventory. Check the source terms before any distribution decision. |
| `REVIEW_ENVIRONMENT` (exit 2) | Check missing, duplicate, differently versioned, changed or unreadable entries. Additional distributions are counted separately. Development tools can cause this result. Repeat in a clean app environment. |
| `CHECK_UNAVAILABLE` (exit 2) | Check the local installation and reference. Do not silently adopt new files as the reference. |

The result excludes the app's own distribution, which has a [separate
check](offline-readiness.md#6c-installation-check). It does not check the
code of a dependency, public source or all vendored content, or authorize
redistribution or deployment. Review terms and releases independently.

## 6C release comparison

Keep three kinds of receipt separate.

| Receipt | Source and use |
|---|---|
| Wheel SHA-256 | The custodian supplies the exact 64 lowercase hex characters for each approved file. The command checks each digest before parsing that file. |
| [Station baseline ID](offline-readiness.md#6c-installation-check) | Derived from the reviewed profile and package and license digests. Compare this with an independently retained ID for the build. |
| [5G.13 transfer ID](station-migration-v1.md) | Identifies a specific protected transfer. Keep it with that transfer. |

1. Confirm the source and build receipts independently. Copy the two
   unmodified wheel files into a separate local folder as `previous.whl`
   and `candidate.whl`. Use these copies only for inspection. Run the
   commands in that folder with a trusted Python installation outside it.
   Never substitute newly computed local hashes for approved receipts.
2. Run `compare`. It reads up to 16 MiB per wheel with up to 1024 entries,
   at most 8 MiB each and 64 MiB total uncompressed. It checks paths,
   required files, sizes and RECORD digests without extraction or import.
   The report contains build IDs and counts of added, removed and changed
   entries. It omits filenames and contents.
3. Stop on `SAME_BUILD`, `PROTECTED_CHANGE` or `CHECK_UNAVAILABLE`.
   Only the current FactoryVision 0.1.0 packaging profile is supported.
   Changes in inference, robustness, model cards, fonts, licensing or
   distribution headers need a separate review. This includes changes
   to METADATA such as package description edits. A `REVIEW_REQUIRED`
   result permits the isolated exercise. All code differences still
   require review. File comparison cannot determine semantic compatibility.
4. Run `update-drill`. It puts actual bytes of both copies into separate
   temporary slots, creates fictional records and a separate copy, and
   reopens a local SQLite selector on each transition. A supervisor retains
   the expected history in memory. Each step checks the records and backup
   before changing the selector. No package is installed or executed by
   this command.

| Exercise | Expected selector outcome |
|---|---|
| Operator requests rollback after simulated acceptance | Previous slot restored |
| Selector transaction closes before commit | Previous slot remains selected |
| Reopen with an unconfirmed trial | Previous slot restored |
| Damaged candidate | Acceptance refused, previous slot restored |
| New records, lost backup or damaged previous slot | Hold for human review, preserve records |

5. After a separately managed installation, use `verify` with
   `--target candidate`. For a return to the previous version use
   `--target previous`. Inspect the requested and observed sides.
   Only `BASELINE_MATCHES` satisfies this file check. An older installation
   without this command can use `factoryvision.readiness station --expected`
   with its independently approved ID. A local comparison cannot authenticate
   the interpreter, package author, external dependencies or metadata service.
6. Before a live change, document the accountable operator, maintenance
   window, safe fallback, migration compatibility, verified restore,
   handling of new writes and an independent go/no-go decision. On failure,
   stop new work and preserve the current records. Have the custodian
   reconcile new data before a separately approved rollback. An older
   application may not understand a newer database. Never restore an old
   database over newer work. Repeat the station, permissions and operator
   checks before reopening service.

## 6C operating windows and support

This is an on-demand review of supplied aggregates. It never polls a
station, inspection database or camera. Use one predeclared workflow,
build and window length. Keep different shifts or conditions separate
when they are not comparable. The custodian supplies limits and confirms
that all windows are consecutive, complete and attributable to the build.
The program checks order and consistency. It cannot verify collection.

```powershell
python -I -B -m factoryvision.maintenance health --template
Get-Content -Raw -Encoding ascii .\windows.json | python -I -B -m factoryvision.maintenance health --expected $ApprovedBaselineId
Get-Content -Raw -Encoding ascii .\windows.json | python -I -B -m factoryvision.maintenance health --expected $ApprovedBaselineId --brief el
```

Supply one ASCII JSON object using the template, up to 48 KiB. Replace
the null build ID with the ID belonging to the observations. Supply
`window_minutes` from 1 to 1440 and 1 to 168 windows. Use positive integers
for the minimum number of requests and the time budget in milliseconds.
A basis point is 0.01 percentage points. Set both maximum rates from
0 to 10000 basis points before collection. No model threshold changes.

| Window field | Meaning |
|---|---|
| `sequence` | Consecutive integer starting at 1 |
| `completed`, `failed`, `interrupted`, `unknown` | Mutually exclusive final counts, up to one million requests in total per window |
| `late` | Subset of completed requests taking longer than `late_after_ms` |

The failure rate divides failures by all requests. The late rate divides
late completions by completions. Comparisons use exact integer counts
before display rounding. Equality with a maximum is allowed. Check the
first occurrence of each issue across the entire series. A later normal
window does not clear an earlier incident.

| Highest priority result | Response |
|---|---|
| `HOLD` | Unconfirmed build, interrupted work or unknown outcome. Keep control with the operator and reconcile outstanding work. |
| `INVESTIGATE` | A failure or late rate exceeded the supplied maximum. Isolate the cause and repeat in a safe environment. |
| `INCOMPLETE` | Too few requests or no completed work in a window. Obtain comparable evidence. |
| `WITHIN_SUBMITTED_LIMITS` | Review the observations and policy separately. No inference about model drift, accuracy or industrial readiness. |

`--brief` renders fixed Markdown actions for the observed categories.
It omits raw counts, build IDs, names, times and paths. Even an incident
category can be sensitive. Keep the report local unless sharing is
authorized. Record the correction, fresh evidence, accountable decision
and any remaining restrictions separately. No automatic incident closure.

## 6B process interruption

Run `restart` in a trusted local environment. A child process stops
abruptly at three distinct points while the supervisor remains alive.
The supervisor checks its receipt against the temporary journal.

| Sender stops | Expected result |
|---|---|
| Before SQLite commit | No committed request, manual mode |
| After commit and before supervisor receipt | Journal discrepancy, hold |
| After supervisor receipt | Pending request retained for manual reconciliation |

The receipt covers a fictional local request. It cannot show delivery to
a device. This sender test keeps the supervisor alive.
It tests no power cut, industrial transport or interlock. Never automatically repeat an uncertain request.

## 6B supervisor loss

Choose **Recovery tests → Test supervisor restart** or run the command
below. This separate rehearsal stops the supervising process itself.

```powershell
python -I -B -m factoryvision.maintenance supervisor
```

Each case uses a private temporary directory. A test supervisor commits
fictional events, writes and flushes a staged checkpoint, and normally
publishes it by replacing the previous checkpoint. The process exits
abruptly at the selected boundary. A fresh interpreter gets only the
instruction to inspect the directory. It receives no in-memory state,
expected receipt or scenario. The harness independently verifies the
committed rows and receipts before and after recovery.

| Stopping point | Expected handling |
|---|---|
| Before the request | Manual start, no request committed |
| Request committed before checkpoint publication | Hold on discrepancy |
| Request saved, no reply | Manual reconciliation with one uncertain request |
| Reply committed before checkpoint publication | Hold on discrepancy |
| Reply and checkpoint saved | Manual start with the recorded reply |

The two holds stop before simulated startup. A staged file cannot replace
a published receipt. The other cases simulate boot and reconnection without
issuing any new request. An uncertain request resists a late reply, resume
and reconciliation without takeover. The CLI returns 0 only for the expected
five outcomes, including the holds. A failed exercise returns 2.

These files are temporary and are removed after the exercise. The test
checks process loss on one trusted host. It cannot prove peer delivery,
detect coordinated rollback of all copies in service, survive a power
cut by design or validate a controller. Never use a rehearsal result to
clear a real pending operation.

## 5K proposal custody

Use only a separately authorized [proposal manifest](../dataset-builder.md)
and separately held version records. The manifest contains sensitive
reconstructible previews and codes. Keep it out of the source tree, shell
history, screenshots and support reports. Run inside a protected environment.
A digest supplied as an argument can be visible in local process metadata.

```powershell
Get-Content -Raw -Encoding ascii .\manifest.json | python -I -B -m factoryvision.maintenance custody --expected $Version --parent $Parent
```

Supply the exact canonical ASCII JSON. A single final shell line ending
is accepted. Omit `--parent` only for the first revision. The check reuses
the existing bounded ledger validation including chronology, conflicts
and expiry. Exact head and immediate predecessor receipts are required.
An invalid or expired chain is refused. A mismatched receipt suppresses
counts. Resolve discrepancies with the custodian before proceeding.

`RECEIPTS_MATCH` reports cumulative and newly added counts, days left to
the first UTC deadline, revisions due then, rights-code changes and the
number of revisions without an account alias. Review each change and
unattributed approval separately. Matching receipts cannot prove rights,
identity, study completeness, independence, label quality or deletion.
Keep existing expiry and withdrawal rules. No archive is opened.

## Οδηγός σταθμού

Άνοιξε **Επισκόπηση → Κέντρο κατάστασης σταθμού**. Για τον διαχειριστή,
η είσοδος βρίσκεται στην **Πρόσβαση επιθεωρήσεων**. Για μια πρώτη δοκιμή
ως τοπικός χρήστης ή επόπτης, επίλεξε **Λειτουργία → Δοκιμή με παράδειγμα**.
Η ένδειξη «Σε παύση» αφορά το παράδειγμα. Για πραγματικό έλεγχο χρειάζεται
ο ανεξάρτητος κωδικός έκδοσης στην **Κατάσταση**. Η επιλογή
**Λήψη δελτίου συμβάντος** χρησιμοποιεί την ενεργή γλώσσα της εφαρμογής.

Στις **Εκδόσεις → Έλεγχος πακέτων εφαρμογής** μπορείς να ελέγξεις το
τρέχον περιβάλλον χωρίς να φορτώσεις αρχεία. Τα πρόσθετα πακέτα μπορεί
να προέρχονται από εργαλεία ανάπτυξης. Η ένδειξη «Χωρίς χωριστό αρχείο
άδειας» απαιτεί χωριστή εξέταση των όρων.

Στις **Δοκιμές ανάκτησης → Δοκιμή επανεκκίνησης εποπτείας** αναμένονται
τρεις χειροκίνητες εκκινήσεις και δύο παύσεις. Καμία πραγματική εργασία
δεν εκτελείται ή επαναλαμβάνεται.

1. Χρησιμοποίησε τα δύο ελεγμένα πακέτα και τους χωριστά φυλαγμένους
   κωδικούς τους. Έλεγξε τη σύγκριση πριν από τη δοκιμή επαναφοράς.
2. Αν έχουν αλλάξει οι εγγραφές, σταμάτησε την παράδοση. Διατήρησε τις
   νέες εγγραφές μέχρι ο υπεύθυνος να επιβεβαιώσει ασφαλή επαναφορά.
3. Για περιστατικό, το `health --brief el` μαζί με το `--expected` δίνει
   ελληνικό δελτίο με ενέργειες ανά ρόλο. Κατέγραψε χωριστά την απόφαση
   συνέχισης. Κάθε αβέβαιο αίτημα χρειάζεται ανθρώπινο έλεγχο.
4. Για προτάσεις δεδομένων, έλεγξε πρώτα την έκδοση, την προηγούμενη
   απόδειξη και την πλησιέστερη λήξη. Η επαλήθευση δεν χορηγεί δικαιώματα
   χρήσης ή εκπαίδευσης.
