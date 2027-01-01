# Offline preparation for 5F-A, 6B and 6C

These commands run in the approved local Windows app environment. Use the
installed wheel for the station check. Run from a trusted local directory
under an account with a private local temporary folder. No camera, controller,
production database or model is required. Each command prints JSON to standard
output. Review the report before sharing. Exit 0 means the command produced
its intended report. Check the status inside it. Exit 2 means invalid input,
a failed check or an unavailable comparison.

```powershell
python -I -B -m factoryvision.readiness evidence
python -I -B -m factoryvision.readiness evidence --template
python -I -B -m factoryvision.readiness integration
python -I -B -m factoryvision.readiness station
```

## 5F-A evidence triage

**Scope warning.** The `evidence` command accepts only the documented Cashew
release. Use the [metal scratch dossier](../reproduction.md#metal-surface-scratch-eligibility)
for the first use case. Do not enter metal part records as Cashew or interpret
a Cashew report as evidence for another product.

The [Cashew dossier](../reproduction.md#cashew-genuinely-independent-confirmation)
remains authoritative. The command starts with an **empty** evidence register
for the single documented release. It does not look up the deposit. A missing
reference means the register contains no pointer, even if a public statement
exists. The observed VisA test remains historical. Acquisition mapping and
prior exposure across all decision makers remain unresolved. The collection
team can supply a kernel-to-frame and recording map. The study owner can
reconcile the complete roster and declarations. The rights holder and
independent reviewers must address use, custody, overlap and label quality.
Kernel boxes alone cannot support defect-pixel localization.

For a separate authorized review, pass one UTF-8 JSON object without a BOM
to `evidence --stdin` (maximum 2 MiB). Use `--template` for the exact keys.
Only fixed labels and positive integer codes up to 999999999 are accepted.
Keep the codebook and supporting evidence separately. Use invented codes
for rehearsal. Never send names, credentials, paths, photos or free text.

* `references` holds pointers to the separately controlled documents. Use
  `null` for unavailable evidence. The report names the responsible role.
  Choose `classification` or `localization` in advance. Localization requires
  a distinct pixel-mask reference.
* `participants` holds at most 256 distinct coded decision makers. An example
  is `{"actor":12,"prior_exposure":"unknown","declaration":null}`.
  Other declarations are `seen` and `none_declared`. An unknown response,
  a missing declaration code or an empty list leaves exposure unresolved.
* `links` holds up to 12000 appearances, for example
  `{"item":4,"frame":2,"recording":1,"lot":5,"partition":"candidate"}`.
  Use consistent codes for the same physical item, frame, recording and lot
  across development, calibration, candidate and observed_test. Use `null`
  for unknown links. Multiple items can share a frame. An item can recur in
  several frames. Missing roles, conflicting sources and cross-role reuse
  remain visible. Exact duplicate appearances in one role are invalid.

`GAPS` calls for investigation. Even `INDEPENDENT_REVIEW_REQUIRED` leaves
access and evaluation closed. Presence of an ID cannot attest to a document,
complete coverage, label validity, accurate grouping or independence.
A separate authorized byte, pixel and near-duplicate audit would be needed.
No 5F-B run, change of threshold or new holdout follows from this report.

## 6B simulated handoffs

The simulation requests only fictional human review. Each case uses a fresh
temporary SQLite journal. Read the ordered events and the final state.

| Case | Expected outcome |
|---|---|
| Duplicate request or stale receipt | Only one request is issued. Only the matching live receipt completes it. |
| Link loss | Reconnection leaves manual control in place. Explicit takeover, reconciliation and resume are required. |
| Timeout | Late receipts cannot resolve uncertainty. After a confirmed missing request, a new number requires explicit resume. |
| Restart with unresolved work | Replay restores the pending number. An incorrect reconciliation leaves it pending in manual mode. |

In the [Station Health Center](../interface.md#station-health-center), the
local owner or administrator can practice a decision after each simulation.
The view reconstructs the pending number from the original events. It pauses
at the first ignored receipt in the duplicate case and at manual takeover
in the other cases. A separate fictional check supplies the evidence for
the decision. Only the matching request number can be reconciled. A correct
answer reveals the remaining events, including any blocked attempts.
Answers stay in the session and never change or repeat the requests.

The journal is checked against an in-process receipt before each change.
Restart is an event inside this process. The receipt and temporary history
do not survive as a durable audit facility. The roles are scripted. No
hardware protocol, actuator, real crash recovery, authenticated operator,
response time or safety guarantee has been tested. Equipment-specific tests
require a separately reviewed design, operator, interlocks and stop plan.

## 6C installation check

The station check uses the reviewed Windows AMD64 CPython 3.14.10 profile
and direct app package versions. It compares the installed package and both
license trees against the wheel installation record with bounded reads,
sizes and SHA-256. It rejects missing and extra files within that scope,
duplicate names and redirected entries. It excludes generated bytecode in
`__pycache__`, launchers, other installation metadata, third-party file
contents and user data. The interpreter, local installation root and
metadata services must already be trusted. Run on a quiescent installation.

| Status | Action |
|---|---|
| `PROFILE_MISMATCH` | Check the runtime, app extra and reviewed lock. |
| `RECORD_UNAVAILABLE_OR_INVALID` | Check for an editable install, missing record, redirect, damaged file or unexpected entry. Stop handover. |
| `RECORD_MATCHES` | Internal consistency only. Obtain an independently retained ID from a reviewed clean installation. |
| `BASELINE_MISMATCH` | Stop handover and investigate the different build or profile. Keep the approved baseline intact. |
| `BASELINE_MATCHES` | Record the comparison and continue the independent station checks. |

```powershell
python -I -B -m factoryvision.readiness station --expected $ApprovedBaselineId
```

Supply exactly 64 lowercase hexadecimal characters. The ID covers the
profile and sorted file digests. A self-comparison only tests the mechanism.
This ID is separate from the [5G.13 transfer ID](station-migration-v1.md).
A local program cannot authenticate its own provenance.

Before deployment, the release owner must verify the source, dependencies,
rights, privacy controls, operator instructions and support contacts. Rehearse
each update and rollback on an isolated station with a verified backup.
The custodian should retain independent receipts and the previous approved
build. On drift, abnormal error rates or unexpected changes, pause the
affected flow, preserve minimal evidence, notify the accountable operator
and document recovery and reapproval. Model drift requires a separate study.
No command authorizes production or commercial use.

## Σύντομος οδηγός

* Το `evidence` καλύπτει μόνο τη συγκεκριμένη συλλογή Cashew. Ξεκινά με κενό
  μητρώο και αναφέρει τα κενά και τους αρμόδιους. Για τη γρατζουνιά σε μέταλλο
  δες το [δελτίο πρώτης χρήσης](metal-scratch-review.md#δελτίο-πρώτης-χρήσης).
  Το 5F-B παραμένει κλειστό.
* Το `integration` εκτελεί τέσσερα σενάρια με πλασματικά αιτήματα. Σε
  εκκρεμή απάντηση χρειάζεται χειροκίνητος έλεγχος πριν από τη συνέχεια.
* Το `station` ελέγχει την εγκατεστημένη έκδοση. Για ανεξάρτητη σύγκριση
  χρειάζεται κωδικός αναφοράς από χωριστά ελεγμένη εγκατάσταση.
  Αν προκύψει διαφορά, σταμάτησε την παράδοση του σταθμού.
* Οι [επιτόπιες δοκιμές](../roadmap.md#attended-checks) παραμένουν ανοικτές.
