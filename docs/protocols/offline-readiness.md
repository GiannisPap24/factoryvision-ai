# Offline preparation for 5F-A, 6B and 6C

These commands run in the approved local Windows app environment. Use the
installed wheel for the station check. Run from a trusted local directory
under an account with a private local temporary folder. No camera, controller,
production database or model is required. Each command prints JSON to standard
output. Review the report before sharing. Exit 0 means the command produced
its intended report. Check the status inside it. Exit 2 means invalid input,
a failed check or an unavailable comparison.

```powershell
python -I -B -m factoryvision.readiness sources
python -I -B -m factoryvision.readiness aluminium
python -I -B -m factoryvision.readiness aluminium --template
python -I -B -m factoryvision.readiness evidence
python -I -B -m factoryvision.readiness evidence --template
python -I -B -m factoryvision.readiness integration
python -I -B -m factoryvision.readiness station
```

## Training preparation

The [5K.2 development registry](../dataset-builder.md#ai-training-foundation)
adds three records alongside the five existing screens. Inspect all eight
with `training`, select one plan or run a separate generated example.

```powershell
python -I -B -m factoryvision.readiness training --source cr7-det
python -I -B -m factoryvision.readiness training --source synthetic-metal
python -I -B -m factoryvision.readiness training --example grouped
python -I -B -m factoryvision.readiness training --example crossing
python -I -B -m factoryvision.readiness training --example quality
python -I -B -m factoryvision.readiness training --example separate
python -I -B -m factoryvision.readiness training --example bridge
```

A successful rehearsal returns zero even if it demonstrates a hold.
For a [coded inventory](../dataset-builder.md#coded-inventory) use
`training --source` with the selected release key, `--inventory-stdin`
and `--expected-sha256` followed by the separate archive digest. Supply
only UTF-8 inventory JSON on standard input. A mismatch or hold returns
2. Zero means human review is still required. This command never reads
archive contents, saves data or authorizes use.

Use `foundation` to rebuild [generated Dataset V1](../dataset-builder.md#generated-dataset-v1)
for one profile. No archive, manifest input, path or credentials are needed.

```powershell
python -I -B -m factoryvision.readiness foundation --source cr7-det --cpu-check
python -I -B -m factoryvision.readiness foundation --source synthetic-metal
python -I -B -m factoryvision.readiness foundation --source cr7-det --case annotations
python -I -B -m factoryvision.readiness foundation --source synthetic-metal --case leakage
```

The default case is `baseline`. A successful rebuild returns zero and
still requires review. The last two examples intentionally return 2
and skip CPU work. A digest mismatch, invalid choice or unavailable
requested CPU check also returns 2.

For comparison, repeat with the same profile and case and pass
`--expected-sha256` followed by the separately retained `manifest_sha256`.
This value covers only the embedded `manifest` in compact JSON with sorted
keys, ASCII escaping and no extra whitespace. Keep the archive receipt
digest separate. The optional CPU report checks pinned package versions
and compares two normalized float32 batches of shape 8 × 3 × 256 × 256.
The 6 MiB figure measures the final tensor, excluding process overhead.

### Custody and overlap

These are checks of declarations. Neither command reads archive bytes,
grants permission, examines images nor disposes of a file. Use only after
the corresponding approval. Digest arguments use 64 lowercase hex characters.
Supply one bounded UTF-8 JSON object on standard input, with no shell
interpolation of its contents. Do not pass names or file paths.

- Use `custody --stdin` with `--source`, `--archive-sha256`,
  `--receipt-sha256` and `--retain-days`. Each takes one value. Match
  the recorded duration exactly. Use a [receipt or paired packet](../dataset-builder.md#receipt-and-label-reconciliation).
  A receipt-only check omits `reconciliation`. A full check returns
  aggregate issues, annotation counts for the retained rows and a review
  digest that binds the receipt and reviewed records.
- Use `overlap --stdin` with `--cr7-det-archive`, `--cr7-det-receipt`,
  `--synthetic-metal-archive` and `--synthetic-metal-receipt`. Supply the
  respective digest for each. The two archive digests must differ.
  The input has exactly `schema` (`fv-training-overlap-v1`), `cr7-det`,
  `synthetic-metal` and `links`. Each source object contains only
  `receipt` and `inventory`. Use null for unknown links, an empty list
  after a completed review with no known links, or up to 20,000 distinct
  objects like `{"cr7-det":2,"synthetic-metal":10,"kind":"derivative"}`.
  Reference existing row IDs. The other kinds are `parent`, `capture`
  and `visual`. The limit for the entire input is 8 MiB.
  Read the [interpretation limits](../dataset-builder.md#cross-source-overlap).

Both commands return zero only for `REVIEW_REQUIRED`. Holds, invalid
inputs, expired receipts and clock conflicts return 2. A failed comparison
must never be used to claim two sets are independent.

### CPU comparison

Generate and inspect a recipe first. The following example uses only
locally drawn inputs and the [fixed timing protocol](../dataset-builder.md#cpu-comparison).
Use `synthetic-metal` for the other profile, with its own recipe.

```powershell
python -I -B -m factoryvision.readiness benchmark --source cr7-det
```

Repeat with `--run-recipe` followed by the printed `recipe_sha256` to
measure. Keep the report JSON and separately retain `report_sha256`.
It covers the canonical report except the digest field itself.
To check the saved JSON, use the same profile with `--verify-stdin`
followed by that separate report digest and supply the report on standard
input (UTF-8, at most 32 KiB). Verification rebuilds the recipe, compares
the reference pixels and recalculates summaries from the samples. A match
does not attest the origin of the samples or repeat the timing. A stopped
run or failed comparison returns 2.

### Experiment Lab

Use the [generated experiments](../dataset-builder.md#experiment-lab) with
the same pinned installation as the app. Each command prints JSON.

```powershell
python -I -B -m factoryvision.readiness lab --strategy all --budget 15
python -I -B -m factoryvision.readiness lab --batches cr7-det
```

For one shape pool use `standard`, `slender` or `expanded`. The shape budget
can be 5, 10 or 15 (default). The batch profile selects the generated
box format (`cr7-det`) or generated image classes (`synthetic-metal`).
Neither profile reads a release. The two commands are independent.

Save a report using **Download experiment (JSON)**. Keep `report_sha256`
separately. It covers the canonical report excluding that field. Use the
corresponding command below with the saved file and the separately held
64-character lowercase hex digest. Batch verification requires the matching
explicit profile and repeats CPU preprocessing.

```powershell
Get-Content -Raw -Encoding utf8 -LiteralPath $report | python -I -B -m factoryvision.readiness lab --verify-stdin $digest
Get-Content -Raw -Encoding utf8 -LiteralPath $report | python -I -B -m factoryvision.readiness lab --batches cr7-det --verify-stdin $digest
```

Supply one UTF-8 JSON object up to 64 KiB with unique keys. Specify each
flag once. Verification rebuilds the experiment, compares all recorded
values and returns `REPRODUCED` with exit code 0 on a match. A failed
check returns `CHECK_UNAVAILABLE` and code 2. A match proves that the
generated result can be reproduced. It conveys no training permission.

### Experiment review

Generate the [nine shape settings and 18 comparisons](../dataset-builder.md#experiment-review)
with the current pinned geometry engine. The command prints a JSON
review with three source reports in ascending limit order. It reads no
station data and starts no CPU batch or Windows rehearsal.

```powershell
python -I -B -m factoryvision.readiness lab --review
```

For an exported full or partial review, set `$report` to the JSON path
and `$digest` to the separately recorded 64-character lowercase
`report_sha256`. The digest covers canonical JSON excluding the outer
digest itself. File formatting can differ. The Markdown is for reading.

```powershell
Get-Content -Raw -Encoding utf8 -LiteralPath $report | python -I -B -m factoryvision.readiness lab --review --verify-stdin $digest
```

Supply one UTF-8 `fv-shape-review-v1` object up to 128 KiB with unique
keys and 1–12 distinct source reports. Use each option once. The review
cannot be combined with `--strategy`, `--budget` or `--batches`. The
verifier rebuilds the ordered sources, checks their digests, consolidates
identical versions, then compares every metric, pairing, flag and the
outer digest. Source order affects identity. Selecting a different pair
on screen does not. A match returns `REPRODUCED` with code 0. Incomplete
or altered records return `CHECK_UNAVAILABLE` with code 2.
Reproduction cannot establish authorship, independent evidence or training
permission.

### Windows stop checks

Use the pinned installation on the station. The first command only prints
the plan. Review the five steps and the linked steel study digest. For a
local rehearsal set `$recipe` to the reviewed `recipe_sha256` and run the
second command. A changed recipe prevents launch.

```powershell
python -I -B -m factoryvision.readiness study-controls
python -I -B -m factoryvision.readiness study-controls --run-recipe $recipe
```

The supervisor runs one fixed synthetic process at a time in a fresh
Windows Job Object. Each job has a 256 MiB commit limit. The process
limit is 256 MiB except in step 2. Each deadline is three seconds except
in step 3.

| Step | Required observation |
|---|---|
| 1 · Control | An 80 MiB request succeeds. |
| 2 · Memory | The same request fails with a 64 MiB process limit. |
| 3 · Deadline | The supervisor stops a waiting process at a 350 ms deadline. |
| 4 · Cancellation | A timer signals cancellation after 250 ms. The process must have resumed before cancellation is accepted. |
| 5 · Recovery | A fresh process completes normally. |

Elapsed times include startup and cleanup. The report records
[peak process commit](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information).
A missing peak, a control peak below 80 MiB or a peak above the configured
limit leaves the measurement inconclusive. The supervisor checks process
exit, an empty job and handle closure after each step. Only a complete
series returns `REHEARSED`. The first discrepancy stops the series.
Unconfirmed cleanup blocks further attempts in the same application
process. Have the station administrator verify cleanup before restarting.

Save the JSON from the CLI or **Download experiment (JSON)**. Record
`report_sha256` separately. Set `$report` to the file path and `$digest`
to that separate digest. Send one UTF-8 object with unique keys, at most
16 KiB. Use each option once and keep execution and verification separate.

```powershell
Get-Content -Raw -Encoding utf8 -LiteralPath $report | python -I -B -m factoryvision.readiness study-controls --verify-stdin $digest
```

`RECORD_MATCHES` checks the saved observations against the current recipe
and digest without launching processes. Timings vary between runs. This
check cannot authenticate the writer or prove the station is still ready.
`STOPPED` and `CHECK_UNAVAILABLE` return exit code 2. No outcome verifies
the [study budget](scratch-study.md#proposed-first-run-after-separate-approval)
or grants dataset access or training permission.

### Steel scratch study

Print the [proposed development protocol](scratch-study.md) without reading
any local data. The result is a draft with all permissions closed.

```powershell
python -I -B -m factoryvision.readiness scratch-study
```

For a custodian review use `scratch-study --stdin` and supply each of
`--archive-sha256`, `--receipt-sha256`, `--screen-sha256` and `--retain-days`
exactly once. Use independent comparison values and the original duration.
Never put names, paths, photos, coordinates or free text in declarations.
Keep coded records and results in the protected area within the same
retention window. Send one UTF-8 JSON object (4 MiB maximum) with exactly
these fields. Extra keys and repeated keys or row tokens within a list fail.

| Field | Required contents |
|---|---|
| `schema` | `fv-scratch-review-v1` |
| `receipt` | Complete original CR7 receipt under the [custody contract](#custody-and-overlap). |
| `screen` | All 4,140 rows with `token`, `component`, `held` (boolean) and `prior` (A, B or held). The last value requires a hold. These are historical review codes. |
| `lineage` | Same token set. Each row has `token`, `plate`, `session`, `lot` and `evidence`. Use null for unknowns. |
| `reviews` | List for technical candidates only. Omit unreviewed tokens. Each entry has `token` and an ordered `opinions` list of one to three objects. Each has `reviewer`, `evidence` and `verdict` (`confirmed`, `uncertain` or `reject`). |

Use opaque tokens, visual component codes and digests of 64 lowercase
hex characters. Use positive integers up to nine digits for all other
codes. A lineage reference may cover several frames. Each quality opinion
needs a unique record reference. Reviewers must differ within a frame.
One confirmation covers the full unchanged annotation review for a routine
candidate. A disagreement requires a third distinct reviewer. The third
decision is permitted only after disagreement. No automated vote replaces
the [quality review](scratch-study.md#review-before-a-split).

Before any reviewer edits, have the custodian check the screen against
the original inventory and retain the output of
`factoryvision.inference.scratch_study.screen_digest(receipt_digest, screen)`
separately. This binds the token-indexed screen to the receipt, schema and
protocol. Recomputing a comparison from an incoming packet defeats that check.
The output review digest also binds lineage and ordered opinions. List order
between frames does not matter.

The check joins equal codes within each of the visual component, plate,
session and lot fields, including across excluded rows. Evidence references
and nulls never link rows. A hold, missing origin, contradictory lots for
one plate, connection across former sides or unresolved quality review
affects the entire connected group. Reason counts overlap. Use
`withheld_total` for the distinct count. Unknown lineage even outside
the proposed subset prevents completing the inventory.

Exit 0 with `REVIEW_REQUIRED` means the coded checks can go to human review.
Exit 2 covers `HOLD`, `EXPIRED`, `CLOCK_CONFLICT` and `CHECK_UNAVAILABLE`.
A hold includes fewer than 16 remaining candidates. No outcome verifies
the declarations, assigns roles, grants access or authorizes a model run.

## Dataset Source Registry

Use `sources` for the whole [5K.1.1 registry](../dataset-builder.md#dataset-source-registry).
Repeat `--source` to select distinct records. The CLI sorts JSON keys.
The exact keys are
`fraunhofer`, `chukyo`, `scratchv2`, `kolektor` and `nattee`.

```powershell
python -I -B -m factoryvision.readiness sources --source fraunhofer --source chukyo
```

The command reads built-in metadata only. It accepts no document references,
file inputs or URLs. A duplicate or unknown key fails with exit 2. A valid
`dataset-source-registry-v1` report returns exit 0 even when every source
is **NOT CLEARED**. Check the review date and citations. A null count is
unknown. The flags for access, import, mixing, training, evaluation and
deployment stay false. Fraunhofer includes [13 open checks](../reproduction.md#fraunhofer-aluminum-plates-dual-dataset).
The separate `aluminium` command still concerns Chukyo only.

## Scientific eligibility report

Use the [5K.1.10 report](../dataset-builder.md#scientific-eligibility-report)
for the proposed FactoryVision Multi-Source Dataset V1 scratch study.
Choose exactly one [registry key](#dataset-source-registry) and one of
`development`, `calibration` or `independent_evaluation`.

```powershell
python -I -B -m factoryvision.readiness eligibility --source fraunhofer --purpose independent_evaluation
```

Exit 0 means the public report was generated. Inspect `decision`,
`open_checks` and `checks`. Each check gives an owner, evidence references
and a missing requirement. All 15 combinations return **NOT CLEARED**.
Invalid, repeated or absent options fail with exit 2 and a generic message.
There is no file, private evidence, network or approval input.

## Aluminium evidence register

**5F-A.2 / 5K · NOT CLEARED.** The `aluminium` command indexes the
[2026-12-30 text review](../reproduction.md#aluminium-plate-scratch-evidence)
of Chukyo University's *Texture Image Dataset with Text of Defect Aspect*,
subset `aluminum`. The date identifies the review. The collection revision
remains unknown. Source links are citations only. The command does not
retrieve, open or authenticate them.

The [AI Dataset Manager](../dataset-builder.md#aluminium-evidence-register)
uses the same checklist and optional JSON template. Its role-filtered
PDF is a reading copy. Use the original template for the command.

**Τι μετράμε.** Μία φυσική πλάκα στην αρχική επιθεώρηση της συμφωνημένης
όψης. Το ερώτημα είναι αν χρειάζεται ανθρώπινος επανέλεγχος. Οι 1.296
εικόνες που δηλώνει το εργαστήριο δεν δίνουν πλήθος ανεξάρτητων πλακών.
Οι 324 εικόνες της κατηγορίας «γρατζουνιά» δεν τεκμηριώνουν 324 υποθέσεις
που χρειάζονται επανέλεγχο. Η αδυναμία αξιολόγησης παραμένει ξεχωριστή
έκβαση. Κάθε γραμμή δείχνει την πηγή, τι γνωρίζουμε, τι λείπει και ποιος
μπορεί να το επιβεβαιώσει. Η συμπλήρωση κωδικού δεν κλείνει την εκκρεμότητα.

Count one plate once for initial referral on the specified face. Link
retakes, additional views, crops and later repair views. Keep
[unable to assess](metal-scratch-review.md#three-inspection-outcomes)
distinct from no visible scratch. The laboratory describes four classes
with 324 images each. Neither a normal label nor another defect class
establishes a reviewed scratch negative. Keep captions out of image inputs.

### Reading the checklist

Each key in `checks` has a `source`, a recorded observation (`known`), the
evidence still `needed` and an `owner` role. The source supports the
observation. Every outstanding check remains `UNVERIFIED`.

| Evidence to reconcile | Checklist keys | Who can supply or assess it |
|---|---|---|
| Revision, inventory, permitted purpose, custody, retention and deletion | `release_inventory`, `use_rights`, `custody` | Custodian, rights holder and data owner |
| Actual face and finish, permitted marks, defect origin, lighting, scale and visibility after resizing | `part_and_face`, `acquisition` | Quality and acquisition leads |
| Unique plate counts, parent frames, retakes, neighbouring crops, sessions, lots and allocation | `physical_plates`, `sessions_and_lots` | Custodian |
| Dated declarations from everyone involved in selecting methods, thresholds and other decisions | `prior_exposure` | Study owner |
| Linked acquisition groups and derivatives across development, calibration and observed tests, plus separately authorized exact and near-duplicate review | `group_separation`, `duplicate_review` | Independent reviewer |
| Label instructions, independent readings, negatives, mixed and uncertain cases, disagreement resolution | `label_protocol`, `reference_cases`, `adjudication` | Annotation lead and independent reviewer |

Different collection names or hashes cannot establish independence.
The [historical tests](../reproduction.md#dataset-eligibility-dossier)
remain observed. A separate `scratch_pixel_masks` note identifies evidence
needed for a future localization claim. Pixel localization, severity,
automatic acceptance and rejection are outside this referral question.

### Recording document references

Use the blank `aluminium --template` for a private checklist. Leave
`schema`, `candidate`, `dossier_date` and the reference keys unchanged.
For each document use `null` if missing or an integer code from 1 to
999999999. Keep the codebook and supporting material separately. Never
include names, paths, URLs, image data, labels or free text in the input.
This example uses one invented pointer in memory.

```powershell
$register = python -I -B -m factoryvision.readiness aluminium --template | ConvertFrom-Json
$register.references.physical_plates = 42
$register | ConvertTo-Json -Compress | python -I -B -m factoryvision.readiness aluminium --stdin
```

The command accepts one UTF-8 JSON object without a BOM, up to 16 KiB.
It writes no files. The example changes only `reference_supplied` for
`physical_plates`. The report omits codes and keeps `distinct_plates` and
`release` null. Even a complete set of pointers leaves `GAPS` and
`NOT CLEARED`. The register cannot authenticate evidence, verify groups,
import a [5K proposal](../dataset-builder.md), grant access or start 5F-B.

First, quality staff can describe the [representative face and an acceptable
mark](metal-scratch-review.md#what-to-decide-first) without a photo.
A later text-only request for the exact revision, rights, finish and
plate-to-view counts needs separate approval. No request has been sent.

## 5F-A evidence triage

**Scope warning.** The `evidence` command accepts only the documented Cashew
release. Use the [aluminium register](#aluminium-evidence-register)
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

* Το `training` παρουσιάζει οκτώ πηγές για ανάπτυξη. Η εντολή
  `training --example crossing` δοκιμάζει διαρροή με συνθετικές εικόνες.
  Δεν εκτελείται λήψη, εκπαίδευση ή έγκριση δεδομένων.

* Το `sources` συγκρίνει πέντε δημόσιες περιγραφές χωρίς σύνδεση.
  Με `--source fraunhofer` βλέπεις τις 13 εκκρεμότητες του Fraunhofer.
  Η έκδοση αναφοράς δεν παρέχει άδεια χρήσης ή ανάμειξης των δεδομένων.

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
