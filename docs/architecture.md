# FactoryVision AI architecture

## Current application flow

```mermaid
flowchart TD
    UI[Streamlit workspace] --> Upload[Bounded image validation]
    Upload -->|Manual mode| Region[Select region and record observation]
    Region -->|Explicit permission| Manual[Manual cases in Reports]
    Manual -->|Requested on a protected station| Second[Different supervisor reviews crop]
    Upload --> Gate[Artifact hash and provenance checks]
    Gate --> CPU[Frozen CPU inference services]
    CPU --> Review[Scores and spatial evidence]
    CPU --> Batch[Completed batch snapshot]
    Batch --> Report[Validated research CSV and JSON]
    Review --> Save{Session saving enabled?}
    Batch --> Save
    Save -->|Yes, with scored inputs| History[Local SQLite scalars]
    History --> Browse[Reports and saved week in Overview]
    Review --> Decision[Human review]
    Batch --> Decision
    Decision -->|Explicit region and retention confirmation| Cases[Local visual memory]
    Cases --> Manage[Reports expiry and case controls]
    Manage -->|Selected grids and confirmed pose| Retrieval[Fixed-frame weighted overlap]
    Review -->|Opt-in transient query in Inspect| Retrieval
    Demo --> Study[Generated retrieval evaluation]
    UI --> Catalog[Metadata and model cards]
    UI --> Demo[Original synthetic geometry]
    Demo --> Patterns[Generated mask and fixed-frame map exercises]
    Demo --> Validate[Validation only]
    Validate --> Export[Separate synthetic CSV and JSON]
```

Real inference requires verified local model files. The synthetic branch never
calls a model and cannot populate a research report. Full images, notes and
editable reviews stay in the session. Saving scalar history and retaining a
visual case require separate actions.
There is no cloud inference or background training. The component
sections below include historical implementation context; current setup is in
the [local guide](local-demo.md), with research prerequisites in
[reproduction](reproduction.md).

## Generated pattern comparisons (5G)

`pattern_demo.py` creates the masks and ranks eligible examples in memory.
`app/pattern_ui.py` renders three views, numeric differences and the exclusion
list. The exercise keeps only control values and flagged example IDs in
session state. `app/demo_ui.py` clears the exercise together with the demo.
It reads neither the inspection history nor the Human Review bundle.
See [Defect Memory practice](model-catalog-demo.md#defect-memory-practice).

## Local synthetic request path (6A)

For [shared workbench access](protocols/local-probe-api-v1.md#local-diagnostics-accounts),
`app/probe_login.py` keeps an opaque session in server-side Streamlit state.
`inference/probe_accounts.py` checks the current account against a local SQLite
store and a process-local grant bound to the workspace, ID, role, credential
generation and fixed deadline. A role supplied by the browser grants no access.
The workbench client checks the operator before touching the request log.
The service rechecks before opening it, on each operation and before dispatch.
Read-only review takes a separate supervisor path without starting a listener.
The administrator manages accounts, log preparation and activity archives.
HTTP grants and Windows caller verification still apply independently.
The independent activity log and its retained copies contain no new identity fields.

For [account activity](protocols/local-probe-api-v1.md#account-activity),
`inference/probe_activity.py` records workbench state transitions under
the service lock and writes a separate review entry for a supervisor check.
The write order is request owner, then account transaction. The account
transaction commits after the request save. An interrupted pair of commits
can leave a mismatch that blocks further runs. The timeline compares
the saved fingerprint with the validated workbench state. It resolves
opaque actor references only after supervisor authorization. System
outcomes remain separate from the named requests that led to them.

For [activity archives](protocols/local-probe-api-v1.md#activity-retention-and-archives),
`probe_client.py` holds the workbench capacity guard while checking the
current journal. `probe_activity.py` binds a preview to the live head,
journal fingerprint and destination. On confirmation, `probe_archive.py`
creates a Windows user-protected file, flushes it, verifies it on readback
and holds the verified file against writes and removal through commit.
A single account transaction records the receipt and removes the covered
live rows only after file verification. It replays the full sequence and
checks the administrator again before commit. File creation and SQLite
commit are separate. A failed operation can leave an unclaimed file.
Every later timeline read or append needs all committed files.

[Offline station recovery](protocols/local-probe-api-v1.md#offline-backup-and-station-replacement)
uses the separate `factoryvision.probe_backup` console. The service reads
the original journal under a shared SQLite transaction, then opens the
private account snapshot in the established lock order. It validates the
seals, archived segments, digest chain and attribution before producing a
bounded logical snapshot. `inference/probe_backup_cipher.py` calls Windows
CNG for authenticated encryption. Restore never opens a supplied SQLite
database or extracts a path from a payload.

On an unused path the service provisions new journal and file identities.
It rebuilds request states through the storage layer and rebinds the current
activity fingerprint. New archive files use the replacement Windows user's
DPAPI. The original source evidence remains separate. It reads back the
committed rows, independent events, grants and archives before publishing
the account marker by a non-replacing rename. The marker includes the
snapshot fingerprint, recovery time and imported count. An unconfirmed
operation may leave a locked workspace and external files. Earlier
versions reject the extended sign-in marker.

`probe_api.py` opens up to two loopback listeners per process, each inside
an explicit context. `inference/probe_service.py` shares a single nonblocking
[worker permit](protocols/local-probe-api-v1.md#resource-limits) across journals.
It serializes cancellation with dispatch and completion, and holds the permit
through cleanup and the final write. `inference/probe_store.py` holds the exclusive SQLite
journal and its companion digest. `inference/probe_worker.py` measures a
fixed frame in a separate Windows job. It reuses the bounded Windows handle
and cleanup helpers. The API has no path to a real inference adapter.

The separate [6A.20 rehearsal](protocols/inference-rehearsal-v1.md) uses
`inference_rehearsal.py` for the opt-in listener and disposable self-check.
`inference/api_rehearsal.py` verifies both diagnostic roles, the fixed program
and generated pattern, then binds one request to its own journal and receipt.
It reuses the probe caller checks, admission lock, cancellation and worker.
The rehearsal also verifies user CPU limits and resource readings. Recovery
can mark an interrupted request and expose status only.

`inference/probe_access.py` issues [separate credentials](protocols/local-probe-api-v1.md#caller-permissions)
for reading, submitting and cancelling. The HTTP handler compares the supplied
credential against in-memory digests and checks the requested operation.
The supervisor still enforces the journal, slot, plan, order and frame rules.
The default listener, stale plans and unresolved execution or cleanup at
launch receive only the status credential. `inference/probe_caller.py`
[checks the Windows caller](protocols/local-probe-api-v1.md#windows-caller-verification)
using the client socket's owning PID and the listener process's original
primary token, logon and session. A failed check blocks service access.
A separate executable cannot call this API with a copied credential.

`app/probe_ui.py` renders the diagnostics inside Demo. Its Streamlit fragment
reads immutable snapshots from `inference/probe_client.py`. Only the client
thread talks to the authenticated API. A run owns one listener for up to five
sequential requests. Opening or refreshing an existing log reads a snapshot
without submitting work. UI reruns never repeat a submission.

For [lost replies](protocols/local-probe-api-v1.md#review-a-lost-reply),
the client keeps a session-only review target with the attempted slot,
pattern and any record witnessed under that listener's exclusive ownership.
The client can read status once before closing a listener whose submit
response failed. A later manual refresh validates the original binding,
acknowledged prefix and observed transition. The review neither writes
a second journal nor restores timings. The board keeps unlinked readings
out of the affected condition. The log still shows the verified records.

One process-wide permit bounds concurrent Demo actions. A scoped supervisor
allows reads on open and refresh. Run grants only the next selected slot or
the ordered five-condition sequence. New workbench logs bind a guard, a
separate workspace digest and a [Windows profile receipt](protocols/local-probe-api-v1.md#continuity-after-restart).
Every transition verifies all three and flushes the profile receipt,
workspace digest and guard in order before committing SQLite. Legacy Demo
logs use a read-only connection without a listener or worker. See [recovery](protocols/local-probe-api-v1.md#workbench-recovery).

When the owner opts into the [independent activity log](protocols/local-probe-api-v1.md#independent-activity-log),
`inference/probe_audit.py` appends the intended transition and state digest
before those three writes. The local digests store the resulting chain head.
The process keeps its original prefix check on the logical state. The outer
`probe_audit.py` command prepares or inspects the external file. Its
[verify action](protocols/local-probe-api-v1.md#verify-the-original-workspace)
holds a SQLite read transaction while the store checks the binding,
all intermediate state digests, the current rows and all three local seals.
Only successful terminal slots contribute scalar readings to reconstruction.
The CLI and [Demo](model-catalog-demo.md#verify-history) share
`probe_client.verify_history`. It takes the Demo client's nonblocking slot,
uses the application root or CLI launch directory, and checks the existing
identity when available. It returns counts and the latest event on agreement
without invoking recovery or registering a new process observation.
Streamlit keeps the result separate from the loaded readings and lost-reply
state. Only an explicit click runs verification. No API route accepts
a location, exposes the event history or enrolls an existing log.

The optional [owner-held copy comparison](protocols/local-probe-api-v1.md#compare-with-a-retained-copy)
runs inside that same read transaction. After verifying the live evidence,
the store checks the bounded, separately opened copy against the exact
bytes already validated. Its original header and every saved transition
must match the start of the live file. The client receives the event count
covered by the copy. Raw bytes remain inside the store and audit modules.
Demo's review mode has no request submission or log-open control.

For [continuity across sessions](protocols/local-probe-api-v1.md#continuity-across-sessions),
the workbench store checks a process-local digest of the previously observed
ordered prefix under the exclusive database lock, before supervisor recovery.
Each successful transition advances the remembered digest before replying.
Only hashed locations, counts and digests survive between actions. This
memory is bounded and disappears when the process exits.

The [frame route](protocols/local-probe-api-v1.md#built-in-frame-transfer)
accepts only fixed synthetic PNGs. The supervisor checks the selected
pattern before reservation. The worker checks its bounded stdin payload
before decoding. `inference/probe_report.py` projects only confirmed
observations and client timings for an explicit JSON download.

The [local protocol](protocols/local-probe-api-v1.md) describes the single
owner, access token, request and resource limits, terminal states and recovery
limits. The older CLI journal, workbench history and model execution ledgers
remain separate. No saved inspection grants execution rights.

## Inspection authorization (5G.7)

`app/inspection_login.py` gates the workbench, clears state at handover
and rechecks the grant on a ten-second fragment while the page is active.
`inference/inspection_access.py` binds a server-only session to the current
rerun. The registry checks station identity, absolute directory, active
account, credential generation, role and a monotonic deadline. Render hints
never authorize a backend request. A deferred inspection download carries
the original handle into its worker and returns no bytes after revocation.
Inspect, Compare and Batch recheck access before publishing late results.
No application role grants filesystem or model distribution rights.

`inference/inspection_vault.py` keeps three logical SQLite databases inside
one profile-protected station file. Reads and writes share the authorization
transaction with the recent event log. The selected database is deserialized
in memory, using the existing schema, validation, expiry and confirmation
contracts. A change reseals the database in chunks bound to the station,
store, generation and position. The protected control record contains
the expected count and digest. Temporary tables stay in memory. Reads
of a protected store can write audit or expiry data. Logical page totals
exclude encryption, log and container overhead. Each database is capped
at 128 MiB. A read may materialize that whole database in memory.

The owner paths described below remain available only in an unenrolled
workspace. See [operator roles](interface.md#inspection-accounts-5g7)
and [recovery limits](../SECURITY.md#inspection-station-recovery).

## Inspection backup and recovery (5G.12)

The offline [inspection backup console](protocols/inspection-backup-v1.md)
authenticates two inspection roles. `inference/inspection_backup.py` keeps
one [read-only SQLite](https://www.sqlite.org/uri.html) transaction open
from source validation through verified publication. It shares the 6A
cipher provider and uses a separate inspection format and key.
`inference/inspection_snapshot.py` streams explicit logical rows and
referenced crop bytes. The same validators check detached enrolled rows
without creating a session. A restore binds to a new station and compares
the committed logical digest and metadata before enabling administrator
access. Credentials and dashboard comparison status stay behind.

## Station migration rehearsal (5G.13)

The [migration console](protocols/station-migration-v1.md) generates a
disposable protected station with fixed synthetic roles and an original
test pattern. `inference/station_migration.py` binds the encrypted copy
to the installed build and checks the exact fixture and source events
before calling the disabled restore stage shared with 5G.12. A digest
of the receiving station marker and transfer ID identifies the target.

The normal roster stays disabled. Scoped trial sessions can read the
generated case as a reader, exercise denied access and record outcomes.
They cannot manage accounts. The write transaction rechecks the grants,
logical snapshot, retention and event prefix before and after promoting
the two fresh credentials. A final committed read yields a repeatable
receipt. The active station and synthetic diagnostic service stay separate.

## Station maintenance

The [maintenance CLI](protocols/station-maintenance.md) shares the installed
identity calculation with `station_check`. `release_pair` checks packaged
bytes and `update_drill` operates a disposable selector. No change reaches
the launcher or a live database. The pure `station_health` domain module
checks supplied counts and `incident_brief` renders fixed actions.
`handoff_restart` reuses the temporary integration journal in child
processes. Only the custody command loads the 5K proposal validator.
These commands run independently of Streamlit sessions.

`supervisor_drill` uses separate supervisor and restart interpreters.
The supervisor publishes one local checkpoint after each selected
commit. Restart reads the published checkpoint and journal, validates
the scripted prefix and simulates manual startup without journal writes.
The parent verifies both the exact prefix and the absence of replay.
`runtime_notices` compares the current interpreter's metadata directories
to the packaged Windows reference without importing the dependencies.
The new controls share the existing Releases and Recovery tests role
checks and revalidate the session before displaying a result.

The [Station Health Center](interface.md#station-health-center) in
`app/station_center.py` calls the same check functions directly. The
Overview and administration routes resolve the live role on the server.
Window review and proposal checks use the operations and dataset export
permissions respectively. Protected downloads revalidate the session on
delivery. The app keeps the latest operating summary in session state
and invalidates it when the reference or installed identity changes.
Changing the uploaded proposal resets both consent and receipt results.
The installed reference check runs only inside the center.

## Operations dashboard (V3.1)

`app/dashboard_ui.py` projects the current role in Overview. Readers and
administrators keep their dedicated routes. The researcher route can read
the pinned experiment index only. It bypasses model readiness, inspection
housekeeping and the multi-workspace router. The owner view selector is
local to unenrolled workspaces. No account role is supplied by the browser.

`inference/operations.py` requires the live operations permission before
reading workload or trends. It constructs separate visual and manual
summaries from bounded inventories. Work links carry a source, stable ID
and version. Reports rechecks the live queue, then the destination checks
the version against its own read. No dashboard link changes a case.
Optional trends read one history transaction, sampling the latest 500 runs
and one extra for truncation in each half-open interval. Links and counts
use the validated source rows. There is no new history table or telemetry.

The camera summary is opt-in numeric session state. Disk space uses the
workspace filesystem. Administrator backup comparison checks a separate
pair against the locked, pre-login files. A successful comparison records
the UTC time in sealed station state. Later changes to inspection store
generations and managed accounts mark it outdated. This state can roll
back with a restored station and cannot prove an independent recovery point.

## Manual inspection (5G.8)

The Inspect router dispatches manual mode before model availability checks.
`app/manual_ui.py` uses the existing upload and still-camera guards.
`app/manual_region.mjs` draws a rectangle on a resized RGB preview.
The server converts integer percentages into half-open pixel bounds on
the validated original. The keyboard sliders and pointer share one region.
Changing the frame replaces the draft ID. Changing the region, source,
group, review request or observation invalidates the retention confirmation.

`inference/manual_store.py` revalidates the input and computes the retained
crop on save. A random case ID rejects duplicate submission of a draft.
A version identifies the reviewed state for crop access, second review and
deletion. Review requires a pending request, a live crop and a different
supervisor ID from the bound session. First observations remain intact.
Expiry invalidates stale versions. Protected stations use the manual store
in the station file. The primary crop has its own sealed payload and random
handle. Expiry and listing check the handle index without opening
every image. Viewing a crop and submitting a second observation each
verify the selected payload. The station transaction removes expired
or deleted regions with their references. Owner mode stores the crop
inline in a separate database. Both modes exclude manual observations
from model results, model history, map retrieval and training.

### Matte aluminium profile

`app/metal_surface_ui.py` adds a manual MetalParts profile. The dashed ROI
and solid evidence box use separate integer percentages. The preview has
no authority over pixel values. `inference/metal_surface.py` measures original
ROI luma and neighbour RMS, checks optional limits and validates a bounded
settings file. Saving through the manual store decodes the upload again,
recomputes warning flags and checks the outcome against the observation.

`app/golden_ui.py` holds an optional reference in Streamlit session state.
`inference/golden_reference.py` samples the fixed original ROI and retains
its full-resolution readings, luma digest and a grayscale thumbnail up to
256 pixels per side. It requires a minimum of 32 sampled pixels per axis.
It computes overlap-normalized, zero-mean cross-correlation with zero-padded
FFT products and integral sums over integer translations up to one fifth
of each side. Search-edge peaks, correlations below 0.75 or a rival within
0.015 outside the peak's 5 × 5 neighbourhood give no usable estimate.
The baseline must first match itself unambiguously. These are engineering
guards for the estimator, with no established field accuracy. They do not
alter research thresholds. A displacement limit must cover at least one
sample step on both axes and fit inside both searchable ranges.

The estimate assumes translation with shared landmarks. It does not rotate,
warp, align evidence, compute physical dimensions or distinguish part motion
from camera motion. Delta limits are optional and inclusive. Comparison
warnings constrain the current form only. The store continues to validate
the original station rules independently and cannot reconstruct a comparison.

#### Surface difference display

`inference/surface_difference.py` consumes the matched reference and current
sample from the same comparison. Registration retains the integer thumbnail
shift alongside its original-pixel interpretation. For a current coordinate
`(x, y)`, the signed difference is current luma minus reference luma at
`(x − dx, y − dy)`. Only the intersecting rectangles contribute. Signed
subtraction prevents byte wrap. Missing margins are marked with NaN, excluded
from the statistics and rendered as neutral stripes.

The default view uses absolute differences. An optional view subtracts
the signed median over the overlap before taking the absolute value. The
fixed palette interpolates between the displayed stops and saturates at
255. Computed values remain unclipped. Overlay alpha is the user's opacity
fraction times the smaller of one and the magnitude divided by 24. The 3 × 3
peaks group sample centres by thirds of the current area. All cells retain
overlap within the estimator's search range. No per-image normalization,
scientific threshold or model output is involved.

`app/surface_difference_ui.py` builds the view on demand inside the golden
reference panel. No derived arrays enter shared caches or case storage.
Placement, quality readings, observation choices and the evidence crop
remain independent of display controls.

#### Manual surface storage

The first surface save adds the strict `fv_surface` table in the parent
transaction and adds 1000 to the manual version. Lower digits retain trace,
repair and cause meanings. The foreign key cascades on deletion and expiry.
The logical backup rebuilds and checks this optional table with its manual
parent. Blind eligibility only consults attribution. The setup JSON contains
no image, outcome, frame digest, filename, free text or identity.

#### Human line on a retained crop

`app/annotation_ui.py` and `surface_line.mjs` draw over the final RGB crop.
The component sends only the draft revision and one point, or two points
for an initial drag. The server validates the edit and binds confirmation
to the resulting line. The save path re-creates the crop from the input.
`inference/surface_annotation.py` validates 2–32 distinct integer (x, y)
pairs at pixel centres. Each coordinate fits in one byte. The first
observation owns the finding type. Neither pixels nor coordinates from
the difference map participate.

The first annotated save adds another 1000 to the manual version and creates
`fv_annotations` in the same transaction. Each row references one
`fv_surface` parent and contains the ordered bytes and a nullable location
verdict. The second review writes the verdict with the reviewer's observation
under the same version check. The snapshot reader verifies the schema,
parent, crop bounds and review state. Case deletion cascades. At crop expiry
the next access removes the line and verdict alongside the original crop,
leaving the ordinary observation history until the case expires.

#### Measurement of a manual trace

`inference/surface_measurement.py` maps each retained pixel centre to the
original half-open crop. For example, the frame X coordinate is
`left + (x + 0.5) * original_width / retained_width - 0.5`. The two ratios
are independent because thumbnail dimensions are rounded. Length is the
sum of segment norms and the chord joins the endpoints. The axis uses
the chord angle modulo 180°. The position follows half the pixel path
and measures percentages from the outer edges of the inspection region.
Verified spans scale each segment separately before physical length and
axis calculations. Derived readings are recomputed from the original
evidence. The display never feeds back into the stored line.

The first optional scale or human grade adds another 1000 to the manual
version. The strict `fv_line_details` table references `fv_annotations`
with cascading deletion. A row can hold two whole pixel spans and two
integer micrometre distances, a grade and its basis, or both groups.
Presence of a group records the author's explicit confirmation. No partial
group, arbitrary text, unassessable outcome or unverified declaration is
accepted. The same validation applies to logical restores. Legacy traces
remain readable in pixels. The provisional grade does not alter either
case observation, review status, asset eligibility or model decisions.

### Temporary reference measurement checks

`app/measurement_check_ui.py` branches before the observation and save
controls. It binds a temporary session to the current manual entry and
validated setup. Losing permission or changing the capture, mode or
profile drops this state. A new component key for each attempt, together
with the drawing revision, prevents late point events or a second button
click from recording the next reading. Switching modes resets the crop.

`inference/measurement_check.py` uses the same original-pixel geometry
as V1.4 with exactly two interior, distinct endpoints. The check holds
the scale fixed. Each series locks the crop and nominal length for three
redraws. No inspection outcome is synthesized. Summary calculations use
unrounded millimetre lengths, sample SD with divisor two and the greatest
pairwise midpoint distance after converting inspection-area percentages
back to the two physical axes. There is no pooling across marks.

The optional `factoryvision.measurement-check.v1` JSON describes one
frame, inspection area, operator-confirmed axis spans, the number of
discarded series and up to nine completed series. Each includes the crop
box in frame percentages, displayed pixel size, nominal length in integer
micrometres, three numeric readings and their summary. The midpoint
coordinates are percentages of the inspection area. Angles use the
physical axes. It has no import path or persistent case schema.

## Surface map on one manual case

`app/surface_map_ui.py` binds the draft to the first finding's capture,
crop, assessment and optional scale. Only the server derives crops from the
original validated input. The first line remains in `fv_annotations`.
`inference/surface_map.py` adds `fv_surface_maps` on the first multi-finding
save, using the next manual schema tier (4000 plus the existing suffix).
Its parent is the original annotation with cascading deletion. Additional
entries use an ordered, bounded canonical array of fixed choices, integer
boxes, points, optional grades and location verdicts. The verified pair of
scales is shared. Each path is measured against its own thumbnail geometry.
Duplicate checks compare paths in full-frame coordinates in both directions,
discarding redundant straight-line samples. Neither proximity nor a crossing
proves that two entries describe the same physical mark.

The renderer projects pixel centres through the original rounded bounds and
uses the original frame only in the live draft. Reports start with a blank
canvas. Distinct secondary crops are packed once in first-appearance order
as bounded RGB, at most four times 128 × 128 × 3 bytes. A protected station
uses one additional sealed payload with a random handle only if needed.
The map shares the original crop's version, 30-day deadline and deletion.
The snapshot reader validates the combined length and counts unique regions.
Second review updates the primary observation and every location in one
transaction. Cause, reinspection and case counts stay case-based.

### Manual surface analytics (V1.7)

`inference/surface_analytics.py` requires operations access before
reading validated case metadata. It resolves repeat identity before
excluding expired traces. Each eligible line uses the measurement module's
path midpoint in the original inspection area. Internal boundaries belong
to the next cell along the axis. The outside edge stays in the fifth cell.
The [counting rules](reporting.md#manual-surface-analytics) separate
per-line distributions from per-inspection zone and week counts.

`app/surface_analytics_ui.py` rebuilds the open report on each rerun.
Spatial pooling requires confirmation bound to the setup, lot selection,
case keys, versions and repeat flags. Filter changes preserve that scope.
Opening a finding passes its case key, version and ordinal to the manual
queue. No image payload, stored aggregate, new schema or background job
is needed for the report.

### Surface patterns and early warnings (V1.8)

`inference/surface_warnings.py` consumes the authorized V1.7 snapshot.
The map and warning view share the same validated selection, alignment
token and item identity. Both exclude ambiguous first saves. The warning
calculation keeps every item in each group of five for reconciliation,
including nonmatches. It groups qualifying lines by zone and type, counts
distinct eligible case keys and links patterns across lots only after
checking each lot separately. See the [rules](reporting.md#early-warning-rules).

`app/surface_analytics_ui.py` renders the current review in the existing
operations panel. It uses opaque widget keys and the same version-checked
manual queue transition for either group. Warning data live only for the
current calculation. There is no new job, data store, network call or
change to a model threshold.

### Manual quality drafts (V1.9)

`app/surface_report_ui.py` scopes consent to one version and language.
`inference/inspection_access.deferred_export` binds a fresh check of the
initiating handle to the download thread. `manual_store.surface_download`
loads the exact retained revision under the usual view transaction, renders
outside the lock, then compares it to a new snapshot under export permission.
Both reads run the normal retention checks. A protected station records
authorization and the final `manual.export` check with a masked target.
These events cannot establish receipt, printing or signature.

`app/surface_report.py` uses ReportLab from the app extra. It serializes
font registration and rendering for the bundled IBM Plex Sans subsets.
The callback carries the selection and locale, with no cached case or PDF.
Only the selected fields in the [PDF contract](reporting.md#manual-metal-pdf)
reach the canvas. No additional persistence, model call or backup format
is involved.

### Manual quality workflow (V1.10)

`app/surface_workflow_ui.py` presents the manual queue filter, rule preview,
explicit confirmations and history. `inference/surface_workflow.py` validates
the limits, calculates the reasons and enforces the available transitions.
The displayed actions are hints. `manual_store` uses protected storage grants
for `quality_rules` and `quality_decision`, reads the exact current revision
and verifies the retained regions before a decision. The actor comes from
the bound station session. The unprotected owner has preview access only.

First activation lazily creates the missing surface tables and two strict
tables in manual schema 5000 plus the existing lower-order schema flags.
The station keeps at most 64 numbered instructions in `fv_quality_rules`.
Each stores a unique code, timestamp, actor, count, grade and optional
positive integer micrometre limit. Compare the unrounded planar length to
that inclusive limit with eight floating-point units in the last place
at the limit for arithmetic noise. This tolerance says nothing about
physical measurement uncertainty.

Each case can have 32 append-only `fv_quality_steps`. A row binds the
source and resulting case versions, rule revision, actor, time, reason
flags, action, basis and optional concession code. No coordinates or
measurements are copied. The current action requires a retained crop, the
latest rule and the exact resulting case version. Publishing rotates the
versions of all retained matte cases, also invalidating deferred PDFs.
Reinspection, second observation, cause changes and crop expiry invalidate
previous actions through the existing version mechanism. A new review can
then start without rewriting the earlier history. Validation checks the
ordered history and re-evaluates the latest current entry against live facts.
Case deletion or expiry removes its steps. Rules remain station configuration.
See [backup compatibility](protocols/inspection-backup-v1.md) for recovery.

## Production identity (5G.9)

`inference/traceability.py` validates seven case-sensitive fields and the
declared entry method. The item key is (product, lot, serial). The other
fields describe each observation. `app/trace_ui.py` binds confirmation to
the input IDs, values and save mode. Source replacement clears the draft.
Review holds the published mapping by image ID, so a later save of a
visual case uses the original mapping. The inspection and model contracts
remain unchanged.

History, visual and manual stores each own an optional strict `fv_trace`
table. The primary key is (parent, image). The parent foreign key cascades
on deletion. Each store writes links and parent in one transaction using
the current inspection account. A traced history append covers exactly
the scored input IDs. A retry must match the original run, mapping and
actor. One visual case links to its evidence image ID. A manual case
links to its single input.

The first traced write adds 10 to the store schema version. History accepts
versions 1 and 11. Manual cases also support version 21 for repairs.
Visual versions 1, 11 and 21 support adding follow-up as versions 2,
12 and 22 respectively. For cases with assessments add 100 to these
versions. Opening a legacy store does not add trace tables. No backfill runs. Older applications
reject the upgraded schema.

`inference/trace_lookup.py` merges filtered history rows with matches in
the bounded case inventories under existing read permissions. It orders
by UTC save time and returns up to 100 records with a truncation flag.
The search keeps no independent persistent index or copy of expired data.
Production links are outside the research snapshots and exports.

## Before and after reinspection (5G.10)

`app/reinspection_ui.py` scopes the draft to the selected case and its
version or visual inventory token. A fresh scan or manual entry supplies
the second identity. The upload, codes and selected action bind confirmation.
The original frame dimensions and percentage rectangle determine the second
crop. Batch first applies its original preview reduction. A 50% blend is a
visual aid for human alignment. No registration or change classifier runs.

`inference/reinspection.py` shares validation and storage for the two case
types. Under the existing write lock each save rechecks the grant, live case
version, production link, both confirmations about setup and alignment,
permission, corrective action and structured conclusion. It decodes the upload
again and repeats the projection from the stored reference. A successful save
rotates the case version. The baseline, follow-up, manual second review,
anomaly map, saved run count and scientific exports are unchanged.

The optional strict `fv_reinspection` table references one parent per row.
The first save adds 10 to an already traced version (11 to 21, 12 to 22).
Adding follow-up to 21 advances it to 22. Manual and visual databases remain
independent. The database enforces one record per case and cascading deletion.
On enrolled stations the manual store seals both regions using distinct
handles. Visual repair crops use a separate sealed namespace alongside the
original visual payload. Expiry checks sealed references and removes both
crops at the original 30-day deadline. Search projects the conclusion from
the parent without giving a repair its own run, identity or retention clock.

## Offline proposals

`app/dataset_ui.py` holds a bounded proposal in a single Reports session.
`inference/dataset_builder.py` reads new uploads through the existing
input exclusions and validates the optional previous cumulative ledger.
Every export revalidates the image records, checks split conflicts and
re-encodes RGB pixels. Only a fixed manifest name and digest-derived PNG
names enter the archive. There is no ZIP import. The station checks export
access before preparing a version and again on delivery. The ledger records
the authenticated supervisor or null for a local owner. Declarations and
limits are documented in the [dataset builder guide](dataset-builder.md).

## Restricted review sessions

Inspection login seals the blind choice into the server session. Only
three visual actions are granted in that session. The workbench is bypassed.
The first request adds 1000 to the visual schema version. The strictly
typed `fv_blind` rows cascade with the original case. Position zero holds
the supervisor request, positions one and two hold time-stamped readings.
A random request identifier supports session skips. A separate random
receipt identifies each answer. Neither identifier grants access.

`inference/blind_review.py` checks current membership and crop lifetime
inside each transaction. It rotates the case version on each append so
competing submissions fail closed. Commit binds the displayed version,
observation and attestations. Reveal requires the caller's own receipt
and a complete request. Supervisor reports suppress partial answers.
No crop copy or outcome is added to the inspection, model or review history.

On blind selection and commitment only, the access layer supplies
`inference/blind_eligibility.py` with the current station transaction.
It queries read-only copies of the protected manual and scalar history
stores one at a time. It checks attribution against the roster, including
disabled identities, and returns matching item keys to the eligibility
filter. The filter follows linked part numbers and product, lot and serial
triples across the retained visual inventory. It keeps this set in memory
for that action. No new permission, persistent index or crop read from
manual storage is needed.

## Root cause analysis (5G.11)

`inference/root_cause.py` validates a fixed defect vocabulary, status, optional
cause and evidence category or reason. Confirmed findings require an explicit
human acknowledgement and evidence beyond visual observation. A recorded
basis is an attestation. The application cannot verify the underlying event.
Author and role come from the active station session. The owner workspace
records an owner role without an account. The store rechecks the grant and
current case version or visual inventory token under the same lock as the write.
The station audits the investigate and confirm actions separately.

The first assessment adds 100 to the case schema version. For example, 1
can become 101 before any production codes are present, and a visual store
with trace, repair and follow-up can become 122. The tens and units keep
their existing meanings. Schema checks require the matching tables and reject
unsupported combinations. Run history is unaffected. The strict `fv_causes`
table has a parent foreign key with cascading deletion and contiguous revision
numbers. Up to 32 entries per case are retained. The final slot requires
supervisor or owner access. A successful append rotates the parent version
without changing capture details, observations, repair or expiry.

`inference/cause_analysis.py` reads each requested case inventory in turn.
These are live reads, without an atomic snapshot across stores. Only a
supervisor or owner can request the report. An unavailable source prevents
partial totals. The report uses metadata and the latest entry per eligible
case. It builds no separate index and loads no crops or models. Case links
use stable source and case IDs, with a version check on open. The
[operator guide](interface.md#root-cause-analysis-5g11) defines the ranking,
group denominators and missing-data rules.

## Local inspection history (5L)

`app/history_ui.py` opens history and controls the session's opt-in. The explicit
run handlers call `inference/inspection_history.py` once after publishing results.
The module validates measurements against the existing evidence and reporting
contracts. A transaction writes one event per random run ID. A repeat with the
same ID must match the complete row. A new explicit run receives a new ID even
when inputs match. No input digest is needed.

Reads open an existing database in read-only mode. An application ID, schema
version, exact table and date index identify the expected layout. Queries use
UTC calendar dates. Reports pages show ten runs. Explicit group actions can
read up to 100 matching runs in a checked snapshot. Overview uses grouped
counts without loading result details. Deletion checks the count and digest
of all IDs in insertion order under a write lock. This assumes trusted local
storage and application-controlled inserts and deletes. The history cannot
establish whether an interrupted request ran or authorize retries.
See [controls and retention](interface.md#local-inspection-history-5l).

## Score comparisons in Defect Memory (5G)

`app/memory_ui.py` presents two separate evidence sources. For saved runs,
the Reports view reuses the filtered export transaction without generating
files. An open history also lets the current Human Review bundle consume
a one-use lookup context from the run handler. This binds the local root
and UTC cutoff to that result before a possible write. An explicit search
reads the most recent earlier category records in one read-only transaction.
Changing the input or clearing the result drops the context.

For review exports, `inference/defect_memory.py` checks size limits and
unique keys, rebuilds evidence, decisions and revisions under the V1
contracts and compares the entire document with the canonical projection.
Duplicate inspection IDs invalidate the group. The ranking projection
retains no notes or input bytes. There is no shared cache, data migration,
automatic join or persistent index. See [ranking and limits](reporting.md#comparing-earlier-scores).

## Batch selection and retention reminders (5G.6.1)

`app/batch_ui.py` projects eligible image IDs from the validated batch.
`app/review_ui.py` maps the visible ID to the review record. A review
selector or queue callback requests the image on the next rerun. The
evidence selector clears an incompatible region filter before rendering.
The two tabs share one selection across Batch and Reports. Drafts belong
to the current session and review generation, keyed by successful record.
They are outside the saved bundle, counters, visual snapshots and exports.

`inference/visual_store.py` returns the housekeeping instant with inventory
metadata. `app/case_library.py` evaluates [expiry windows](interface.md#expiry-warnings-5g61)
against that instant without loading images. The filtered queue binds its
visible keys to widget identity because time alone can move a case into it.
The database schema and retention deadlines are unchanged.

## Visual case storage (5G.1)

`app/visual_memory_ui.py` projects a single selected observation from the
live review bundle. `inference/visual_case.py` binds the result to the review,
checks geometry and limits the RGB region to 256 pixels on the longest side.
Batch uses the existing 384-pixel maximum preview for the crop. Brightness
is the mean luma of the retained thumbnail. No surrounding image is stored.
The full-frame map is sampled on a normalized 64 × 64 grid and quantized
relative to the raw map maximum. A zero maximum yields a zero grid. The
viewer restores the original aspect ratio. Batch projects 4096 bytes per
successful result in session before releasing its raw map. This display
grid has no registration or descriptor compatibility guarantee.

`inference/visual_store.py` owns the separate visual database. The result
key covers the opaque review ID, input ordinal and model. Each save or pin
gets a new version. Membership, versions and thumbnail availability bind
confirmation to the displayed inventory. Each operation takes a SQLite
write lock and checks application ID, schema version and table definition.
Expiry precedes the requested action, including stale confirmations.
The visual store has no effect on existing export schemas, run ledgers,
training or inference. See [operator controls](interface.md#visual-memory-5g1).

## Fixed-frame retrieval (5G.2)

`app/retrieval_ui.py` projects validated entries into profiles without scores,
observations, pin state or photos. The operator confirms pose for the current
inventory, query and selected IDs. `visual_store.load_grids` checks expiry and
that same inventory inside one transaction before reading only the requested
grids. No new database fields, cached descriptors or retrieval exports exist.
`retrieval_demo.py` supplies separate generated profiles and grids.

`inference/visual_retrieval.py` applies the [eligibility checks](interface.md#visual-retrieval-5g2)
before ranking. For **fv-grid-v1**, neither the setup number nor region overlap
establishes alignment. The engine never translates, rotates or rescales a mark
to improve its score. It rejects identical grids spanning physical groups
among the query and eligible selected views.

1. Use cell centres inside the selected percentage rectangle, left and top
   inclusive. Require at least four cells per axis and a positive raw maximum.
2. Let M be the integer floor of the whole-grid median and C the region peak
   minus M. Require C and the region's intensity range to each reach 32 on
   the 0–255 scale. Inside the rectangle use
   `max(0, intensity − M − floor(C / 5))`, elsewhere zero. Require four
   positive cells. Keep the 64 × 64 weights in place.
3. Divide the sum of cellwise minima by the sum of maxima. Exclude zero
   overlap. Rank by exact fractions. Keep the largest overlap per part,
   breaking within-part ties by newest save then case ID. If multiple parts
   lie within 0.02 of the highest value, group them by ID without preselection.

These are exploratory retrieval rules. They leave all inspection thresholds
and decisions untouched. See [generated scenarios](model-catalog-demo.md#generated-map-retrieval)
and the [evaluation plan](roadmap.md).

## Live comparison and case scope (5G.3–5G.4)

`visual_case.project` checks the same evidence and geometry for a transient
region and for the explicit save preview. Only `prepare` builds an archive
record. `app/retrieval_ui.py` anchors the current query to the first review
bundle timestamp in integer UTC microseconds. The session widget scope
binds its generation, profile, map, inventory and selected IDs. Comparison
reads metadata and explicitly selected grids. Displaying an earlier photo
requires another action and a fresh token check. No automatic archive,
result rerun or dependency on scalar recording is involved.

`app/case_library.py` applies combined metadata filters before selection
and saved-map retrieval. Its filter scope also separates widget identities
for viewing, retention and deletion. The transaction always uses the
complete inventory token. A filtered view never offers whole-store deletion.

## Case follow-up (5G.6)

`inference/follow_up.py` validates transitions, timestamps expressed as UTC
days, assignments and outcomes. `inference/visual_store.py` checks the same
rules on replay with consecutive revisions and nondecreasing timestamps.
The first confirmed change adds the strict `fv_follow_up` child table to
the v1 store and advances its schema to v2 in the write transaction.
Initial reads leave v1 intact. Both schemas are checked before expiry.
Foreign keys cascade case deletion to all changes. The crop has its own clock.

Every change checks the entire inventory, appends one revision and rotates
the case version under the same lock. `app/case_library.py` scopes both
selection and retrieval. `app/follow_up_ui.py` binds confirmation to the
view, case, UTC day and proposed fields. Human Review, immutable visual
details, comparison inputs, exports and scalar records stay separate.
See [case follow-up](interface.md#case-follow-up-5g6).

## Retrieval evaluation (5G.5)

`retrieval_study.py` supplies fixed generated partitions and a separate
label mapping. `inference/retrieval_evaluation.py` rejects repeated keys,
inspections, part or acquisition groups, identical grids, inconsistent
source geometry, time order and missing labels. The evaluator calls the
same search on each held-out item without passing labels. `app/study_ui.py`
shows denominators and lets the operator inspect failure examples.
See the [protocol and remaining evidence](retrieval-evaluation.md).

## Milestone 5B registry and experiment evidence

`inference/model_registry.py` wraps the existing CatalogEntry and ModelInfo contracts;
model IDs, expected hashes, thresholds and service verification keep their original
authorities. An artifact version is `sha256:<existing artifact digest>`, not a new
mutable alias. Frozen schema-v1 records bind model, dataset, artifact and evidence.

Historical evidence is projected from exact allowlisted, SHA-256-pinned installed
manifests and model cards. Pins detect unreviewed package changes, not publisher
identity. Reads are bounded to 256 KiB. Paths within manifests are never followed
by the index. JSON export contains metadata only. The index has no write/import,
directory discovery, model deserialization, training or network operation.

The existing Model Catalog workspace calls `app/registry_ui.py` for provenance and
category/status filters. All eight workspaces, inference, batch, reports and human
review contracts remain in place. Six model evidence summaries and two integrity
summaries do not imply eight trained experiments. Missing fields remain null.
See [5B](milestone-5b-model-registry.md) for source mapping and limitations.

## Milestone 4C catalog and demonstration

The single Streamlit frontend adds Model Catalog and Synthetic demo pages.
`inference/model_catalog.py` projects existing compatible IDs, reporting identity
metadata and original service availability verification into frozen typed entries.
Descriptive method annotations do not become a second artifact registry. Catalog
inspection never deserializes checkpoints or executes inference.

`demo.py` generates original geometric inputs and validates a separate immutable
demo document with no scores or model identity. `app/demo_ui.py` stores its prepared
CSV/JSON in a dedicated session key; page/category changes clear it. Research
results and schema-v1 reports never accept this schema. Existing six inference
services, batch coordinator and report contracts are unchanged.

`scripts/ci_check.py` is shared by local source-only verification and the active
Windows GitHub Actions workflow. It installs the built wheel into an isolated runtime and checks
the app from an empty directory. See [catalog/demo](model-catalog-demo.md) and
[CI](ci.md). The [hosted run for 8e8dade](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/40380407763)
passed 711 tests with 98.09% combined statement and branch coverage, distribution checks and a fresh-install smoke.
See [current runs](https://github.com/GiannisPap24/factoryvision-ai/actions) for later commits.

## Milestone 4A presentation and session lifecycle

The single Streamlit frontend shares `app/presentation.py` for local CSS, availability/help, workflow cards and category switching. Category changes clear both result sets, upload widget references and consent. Model/image/consent changes invalidate stale results. The UI catches CPU runtime/memory failures without exposing private exception text. No new service, model or dataset was introduced. Pillow was updated from 12.3.0 to 13.0.0 for documented decoder advisories; upload parsing now restricts formats before decoding. The application still performs no downloads or network inference. Model resources remain cached separately from per-session images; all existing identity checks still execute. See [local demo](local-demo.md).

FactoryVision AI is a local research package for future industrial visual anomaly detection and localization. The current application exposes six registered methods across Cashew and experimental MetalParts. The sections below preserve the research sequence: Milestone 2A introduced the compact autoencoder and normal calibration; 2B added historical held-out evaluation and the spatial mean baseline. Further research or deployment follows the separately gated roadmap.

## Implemented package

~~~text
src/factoryvision/
  config/__init__.py      immutable validation settings
  domain/
    contracts.py         source, dataset, sample, split provenance and manifest
    errors.py            stable Issue and ContractError
    paths.py             pure cross-platform lexical path checks
    validation.py        pure manifest consistency/leakage rules
  data/
    archive.py           bounded tar inspection and selective Cashew extraction
    images.py            bounded RGB/mask decode, Dataset and CPU DataLoader
    visa.py              official CSV ingestion and exact-content integrity audit
    manifest.py          strict bounded JSON I/O and canonical fingerprints
    filesystem.py        opt-in file existence and containment checks
    splits.py            deterministic normal-only group assignment
  models/autoencoder.py compact convolutional RGB autoencoder
  training/config.py    bounded immutable experiment configuration
  training/engine.py    normal-only optimizer steps, validation and early stopping
  training/checkpoint.py atomic state_dict artifacts and compatibility checks
  evaluation/reconstruction.py image/spatial errors and normal quantile calibration
  evaluation/metrics.py standard ranking, threshold counts and paired bootstrap
  evaluation/pipeline.py bounded ordered inference and report aggregation
  evaluation/protocol.py immutable protocol and model artifact verification
  models/spatial_mean.py training-only spatial reference
  inference/             frozen six-model services, uploads, catalog, batches and reports
  app/                   optional local Streamlit interface
  demo.py                explicit synthetic workflow without model inference
  cli.py                 offline validate-manifest command
  __main__.py            python -m factoryvision entry point
tests/
  fixtures/              12 fabricated metadata records; no dataset images
scripts/
  check_quality.py       common terminal/VS Code checks
  debug_manifest.py      small debugger target
~~~

The domain depends only on the standard library. Data adapters depend on domain contracts; CLI orchestrates settings, loading and optional filesystem validation. No domain operation downloads data or reads image contents.

Constructors check individual types/values. Manifest construction checks shape and immutability; call validate_manifest to obtain sorted relational issues, or require_valid_manifest to raise ContractError. The JSON loader and split function always enforce relational validation. Keeping this distinction explicit allows tests and callers to inspect contradictory candidate manifests without mutation.

All containers inside accepted contracts are immutable tuples or frozen dataclasses. JSON decoding rejects missing and unknown fields. Source records distinguish genuine VisA provenance from fabricated fixtures. Canonical serialization sorts samples by stable ID before hashing; returned dictionaries are detached copies.

Filesystem resolution is optional and separate from pure validation. It rejects links/junctions escaping the root and requires existing files. It does not decode images, verify supplied hashes or provide an atomic secure-open operation against concurrent filesystem changes.

## Technology decisions

Windows AMD64 / Python 3.14.10, local uv 0.13.5, pytest, pytest-cov and Ruff. Hatchling builds wheels and source distributions. Runtime dependencies are [torch 2.14.1+cpu and torchvision 0.29.1+cpu](local-demo.md#windows-application-dependency-compatibility), NumPy, Pillow and scikit-learn 1.9.1. The explicit CPU package index and Windows AMD64 lock prevent accidental GPU selection. The optional Streamlit frontend calls reusable in-process inference services. Optional scalar history uses Python's SQLite module. There is no remote inference service or experiment tracker. The sections below retain the sequence of research boundaries; the application and reporting sections describe the current implementation.

The domain remains standard-library only. Acquisition is an explicit script, separate from package imports and default tests. Archive preflight examines all members before writing only Cashew and necessary metadata into a new directory. VisA ingestion reconciles the one-class CSV with category annotations, hashes bytes/decoded RGB pixels and enriches the immutable manifest before splitting. Image loading decodes one sample on demand; zero-worker DataLoaders keep ordering and memory predictable. See dataset-preparation.md for resource limits, interfaces and caveats.

The implemented 37,763-parameter autoencoder is trained with Adam and MSE using 315 approved normals. A separate 67-normal validation partition selects the checkpoint, then 68 normals establish the predeclared provisional threshold. The script never constructs a test-model loader. A later PatchCore comparison needs separate pretrained-weight provenance. GPU use requires a new AMD compatibility checkpoint; no GPU backend is configured here.

Use simple explicit functions and contracts until real experiments establish additional requirements. Keep experiment orchestration in scripts/train_cashew.py and reusable mechanisms in the package. The explicit screening script and data/leakage.py compute heuristic cross-partition candidates without changing membership. See training.md for architecture, run evidence and remaining independence limitations.

## Frozen evaluation boundary

The preparation script fits only the mean reference and calibrates on normal calibration records, then seals reference/threshold, source and artifact hashes before test prediction. The one-shot evaluator verifies that seal, uses the same test loader for both models, saves raw maps/per-image results, and computes bounded pooled metrics. Metric replay and synthetic debugging are separate commands. Neither operation trains the AE or changes thresholds. See [evaluation-protocol.md](evaluation-protocol.md).

## Feature-memory development boundary

Milestone 2C adds models/feature_memory.py for frozen ResNet18 layer2/layer3 extraction and bounded 1-NN patch scoring; data/development.py restricts image access to normal development partitions and supplies a Python file-open allowlist plus deterministic checkerboards. evaluation/feature_development.py scores only validation/calibration normals and enforces calibration identity. training/feature_artifacts.py binds a weights-only tensor bank to recipe, pretrained-weight, manifest and fitting-ID provenance. scripts/feature_experiment.py orchestrates explicit one-shot fit/development evaluation. Existing 2A/2B source and artifacts remain unchanged; no new dependency, service or inference API was added. See [feature-memory.md](feature-memory.md) for exact shapes and deviations from published PatchCore.

## Student-teacher development boundary

Milestone 2D adds models/student_teacher.py (frozen raw ResNet18 layer2/layer3 teacher, compact trainable student and unit-feature discrepancy), training/student_engine.py (exact normal membership, finite gradients, bounded configuration and ordered validation/calibration scoring), and training/student_artifacts.py (student state_dict with teacher/dataset/recipe provenance). scripts/student_experiment.py performs explicit smoke, bounded training and development evaluation in new one-shot runs. The accepted feature-memory/AE implementations and artifacts remain unchanged. No service or new dependency is introduced. See [student-training.md](student-training.md).

## Milestone 3A application boundary

The optional Streamlit application sits above a reusable CPU inference service.
`inference/uploads.py` validates memory-only bytes; `inference/service.py` verifies
pinned assets and delegates to the original model implementations;
`inference/visualization.py` reprojects display maps without changing scores.
`app/ui.py` owns session presentation and explicit run controls; `app/__main__.py`
enforces loopback settings. No training or evaluation entrypoint is called.
See [inference design](inference.md) for identities, score semantics and privacy.
Model instances are process-cached, guarded by a lock and inference mode. Uploads
and results are session-local; changing inputs invalidates results.

## Milestone 3E experimental MetalParts path

The existing Cashew InspectionService and four adapters remain intact. A separate
MetalPartsService uses package-pinned metadata and checkpoint hashes, the original
safe CPU loader and complete native reconstruction. It returns the existing
InspectionResult contract with null threshold/decision. The app category selector
routes to separate presentation code and clears stale results when categories
change; model caches contain weights only. No upload is saved to disk.

Source-development diagnostics use a separate source-training allowlist, preserving
the stricter 3D normal-only guard. An audit freezes the exact source inventory,
3D split, code, protocol and checkpoint before one inference pass. Native maps are
streamed to ignored artifacts; fixed pixel histograms bound metric memory. Research
summary JSON contains descriptive numbers and verified local preview references,
not third-party image bytes. Existing official-test upload hashes are supplemented
with MetalParts hashes from prior metadata, without reading target payloads.

See the [3E protocol](metalparts-development-diagnostic-protocol.md) and
[MetalParts model card](metalparts-model-card.md).

## Milestone 3F addition

`models/metalparts_memory.py` adapts the frozen feature extractor to native tiles
and traces each sampled descriptor to its permitted normal fitting parent.
`training/metalparts_memory.py` validates the separate category-bound bank identity
and weights-only artifact. `evaluation/metalparts_comparison.py` preserves the
existing native pixel ranking semantics with a bounded extensible distance histogram.
`inference/metalparts_feature.py` verifies package-pinned assets before each cached
use. The app selects either MetalParts method or both; its view never fits a bank.
Existing AE, Cashew models, upload guards and old result registries are preserved.
See [frozen protocol](metalparts-feature-memory-protocol.md) and
[3F report](milestone-3f-metalparts-feature-memory.md).

## Milestone 4B1 batch orchestration

`app/batch_ui.py` owns one session-local selection and immutable completed report.
`inference/batch.py` validates byte payloads, category/model compatibility, ordered
content identity and budgets. `BatchService` calls the original `inspect` methods
one image at a time. No preprocessing, loader, scoring or threshold is duplicated.
Only compact PNG display previews and scalar results survive each iteration;
decoded images/maps are released. Progress callbacks report finished rows, while
the UI publishes results only after a complete return. A started marker prevents
silent replay after success or interruption. No inference occurs during preview,
widget reruns or startup. See [4B1](local-demo.md) for schema,
error boundaries, measured resources and limitations.

## Scalar reporting boundary (4B2)

`inference/reporting.py` projects the authoritative frozen BatchReport into validated
immutable scalar contracts; it has no inference, Streamlit or output-file dependency.
Approved installed metadata supplies model identity and frozen thresholds.
`app/report_ui.py` stores the report and CSV/JSON bytes beside their exact source
snapshot in session state. Existing batch/category lifecycle reset paths remove
this state. Downloads use prepared bytes without rerunning the script. No global
report cache, service, database or secondary inference path is introduced.
See [reporting and security contract](reporting.md).

## Industrial Precision presentation (4D-UX)

One Streamlit app retains the existing inference boundary. `app/presentation.py`
centralizes headings, overview, native tables, legends and session transitions.
`app/theme.toml` is packaged and explicitly selected by `python -m factoryvision.app`;
the source `.streamlit/config.toml` carries the same theme for direct development.
Static CSS only targets documented keyed-container classes and semantic elements.
It supplies card surfaces, focus/selection cues, wrapped labels and contained table
scrolling; no untrusted HTML, external fonts or UI dependencies are introduced.

For V3.3, `app/widget_accessibility.js` extends the native Streamlit 1.66
widgets where the Python API lacks a button label or scroll-container tab
order. It sets the group role on the labelled upload zone and on each
labelled file chip that lacks a role. This associates the native file name
and size with Remove without adding a tab stop. The Greek upload button gets
a programmatic name that CSS also uses for its visible text. The observer
preserves the separate native add and remove actions. It makes the two
catalog table viewports named keyboard regions only while they overflow.
Resize and mount observers handle reflow, disclosure and rerender.
Changing language replaces the observers. Only the fixed locale and packaged
script enter the executable markup. The script reads no files, filenames,
table values or camera frames and registers no keyboard handlers.
The Pixel detail shortcut inherits its button's text color at full opacity
on the same surface. Streamlit still handles Alt+I in both directions.

Inspect permits one compatible method; Compare permits several. Both use the
original adapters. Page/category changes reset uploads, results and consent. The
Batch Inspection/Reports pair retains a completed immutable snapshot; returning
from Reports displays an archive view until Clear batch. This explicitly handles
Streamlit removing uploader widget state when the widget leaves the page.

Result tabs share aligned originals, warm heatmaps, overlays and supported
reconstructions. Only RGB display stops changed: numerical anomaly maps, per-image
maximum normalization, bilinear display interpolation and 45% overlay alpha are
unchanged. Model-card copies and the theme are owned text resources in the wheel.
