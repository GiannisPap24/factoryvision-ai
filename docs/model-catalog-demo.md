# Model Catalog and synthetic demonstration

Run the existing app from the repository root with
`.venv-31410/Scripts/python.exe -m factoryvision.app`. It binds `127.0.0.1:8501`.
No research data or weights are needed for these two pages.

## Model Catalog

Choose **Models** in the header. Compact Cashew and MetalParts sections
group four and two methods, with learning method, scientific status and a local Markdown
model-card download. These presentation copies preserve accepted scientific text;
relative links become explicit source-distribution paths so standalone downloads
do not contain broken local hyperlinks. The overview lists all six registered
methods; the detail selector follows the selected category. It does not change
the model selections used by image or batch inspection. Category remains the shared
header control. **Catalog method** selects details within that category. A shared
unavailable notice appears only when every method in a group is unavailable;
mixed availability shows each method's status. Details retain family, outputs,
runtime and expandable artifact identity, provenance and scientific limitations.

The typed projection in `inference/model_catalog.py` reads compatible IDs from
`batch.models`, identity/threshold metadata from `reporting.model_info` and its
existing packaged manifests, and availability from the original service verifiers.
Only descriptive method annotations are added. There is no second registration,
checkpoint search path, threshold source, or model-loading implementation.

Details distinguish trained autoencoders/student, fitted statistical reference,
and frozen-feature memory banks. They show preprocessing, outputs, pretrained
provenance, frozen threshold availability, research status and model-card paths.
Expected artifact SHA-256 and locally verified SHA-256 are separate fields.
Verified means file and metadata checks passed; runtime tensors are checked when
explicit inference loads the model. Catalog viewing never deserializes weights.

Missing, changed or incomplete artifacts are unavailable, with setup guidance;
the expected identity is never presented as proof of local availability. There
are no downloads on navigation. The upstream provenance link opens only when
clicked and is not an instruction to acquire or redistribute weights.

## Model Management Center

Open the center at the top of **Models**. Each of the six registered
methods has a single content-addressed version. **Version record** reads
the same validated [5B evidence](#registry-and-historical-evidence-5b)
as the catalog. It shows the artifact and partition fingerprints, run,
recorded data revision and the metrics or the reason they are absent.
The historical Cashew registry supplies a partition fingerprint but no
dataset revision field. Its observed official test cannot confirm a new
model. MetalParts results remain exploratory. A proposed 5K split has no
automatic link to these experiments.

Operators can read the version record. The local owner or a signed-in
inspection supervisor can also use the following tasks.

1. **Compare an export**. Get the unchanged JSON from **Version and
   recorded provenance → Download registry metadata (JSON)**. Select
   the intended method and compare the file. The check recognizes exact
   public exports, the same version with different local availability
   and another registered method. Unknown bytes, including reformatted
   JSON, stay unverified. Only original exports up to 64 KiB qualify.
   Never upload model files, a dataset ledger or a private report.
2. **Rehearse a rollback**. Select **Compatible update**, compare the
   generated model and data identities and confirm the simulated change.
   Move from version 2 to 3, check the return target and confirm again to
   restore version 2 with its original evidence. Reset starts a fresh
   exercise. Seven other scenarios demonstrate missing files, incompatible
   input, an older candidate, wrong model or dataset evidence, an
   unapproved data revision and unavailable rollback files. If the
   previous release is unavailable the simulation stays on version 3.

The exercise uses only generated metadata in the current session. It has
no execution, installation, promotion or real rollback operation. File
verification alone cannot establish compatibility during inference. A
matching public JSON cannot authenticate its origin or authorize data use.

## Synthetic demo

Choose **Demo**, then **Generate synthetic demo**. The page prominently
states: **Synthetic workflow demonstration — not real model inference or defect detection.**

Two original geometric images are generated in memory (384 × 320 RGB rectangle
and ellipse), together with deliberately invalid bytes. The real bounded image
decoder validates them: two accepted, one rejected. No model is loaded or called.
No training, anomaly scoring, probabilities, thresholding or defect judgments occur.
Category selection does not make these examples category-matched research data.

The two images remain paired on desktop and mobile. **Input validation** separates
valid and rejected inputs; **Not computed** is a display label, while exported
scores, thresholds and research flags remain null. **Review & exports** jumps to
the demo downloads and expandable **Human Review & review exports** section.
Review exports remain available before saving: they contain two pending records
with empty notes, null review timestamps and no revision history. Saving remains
explicit; regeneration starts a fresh review of the new demo object.

Explicit CSV/JSON buttons export the separate `synthetic-workflow-v1` schema.
Every export retains its warning, `inference_executed=false`, null model/artifact
identity and null scores, thresholds and research flags. The deterministic ID
is a digest of the validated demo document. CSV uses the existing spreadsheet
cell guard. The real research report builder rejects this unrelated demo schema.

Each exported JSON row repeats the schema, notice and inference flag so a row
copied on its own still identifies its origin. These three repeated fields are
export annotations. The v1 identity is computed on the canonical document
before adding them, preserving the ID and CSV for earlier exports.

Nothing is saved automatically. **Clear synthetic demo**, page changes and category
changes invalidate the demo state/downloads. Demo state never populates image or
batch results. Browser downloads are explicit files under the user's control.
For actual inference, independently acquire the permitted prerequisites described
in [reproduction](reproduction.md); demo records cannot replace that evidence.

### Additional synthetic exercises

After generating the demo, open **Two-view verification** and choose the
second mark's behaviour. Change horizontal travel from 0 to 80 px, vertical
travel from −8 to +8 px (positive down) and clockwise rotation from −7° to +7°.
Two exact-colour pins estimate rigid motion using
the change in direction and midpoint of their connecting line. A third pin
at lower left checks the fit without contributing to it. Try **Hidden** or
**Displaced**. A missing, incomplete or repeated pin, a span change over
1.5 px or a check pin error above 2 px prevents a movement conclusion.
The span tolerance allows for rounding two pin centres onto the pixel grid.

The two candidate mark positions must be more than 6 px apart. A complete
amber mark within 3 px of either position is consistent with that motion,
unless the distances differ by at most 3 px. This accounts for both midpoint
rounding and the separate rounding of the moving mark and fitting pins. At
48 px horizontal travel with other controls at zero, partial movement is 24 px
from both and remains ambiguous. A missing or duplicated mark gives no match.
**Show predicted positions** draws a cyan square for the moving prediction
and a white ring for the stationary prediction on a copy after measurement.
The amber dot shows the observed centre. These tolerances belong to the generated
diagrams only. A positional match alone cannot establish cause or a defect.

**Batch Intelligence** demonstrates the [region grid](reporting.md) on six
generated patterns. Three peaks land at top left and one at bottom right.
Open **Frame contributions** to verify the two exclusions. Pattern 5 is flat
and pattern 6 repeats pattern 1.

Under **Compare frame and part coordinates**, select **Fixed on part**.
Four marks occupy two camera regions but only one region after mapping them
back to the reference plate. **Fixed in frame** reverses the pattern. Both
grids use the same four items out of eight views. Each known item gets one
attempt. The repeat of B, failed alignment, missing mark and mark within 2 px
of a grid boundary are excluded from both grids. The exercises use generated
IDs and colours. They leave the original demo, reviews and exports unchanged.

### Defect Memory practice

After **Generate synthetic demo**, expand **Defect Memory · Synthetic examples**.
Choose **Open ring**. At the initial position, the query Q1 and example C1
share 125 of 643 marked pixels (19.4%) before shifting. With **Allow small
shifts**, moving C1 two pixels right and four down gives 369 of 399 (92.5%).
The first two images stay in their original positions. White in the overlay
shows shared pixels, teal shows only the query and amber shows only the
example. Counts provide the same information without colour.

Select another ranked example or **Flag C1 for follow-up**. **Flagged only**
filters the visible list while preserving ranks across the full eligible set.
Flags identify examples within this generated demo. They cannot change a
review, add a history record, affect ranking or appear in an export. Clearing
or regenerating the demo, switching category or leaving Demo clears the flags.

Expand **Example origins and exclusions** to audit all nine views. The four
eligible items have one view each. A2 repeats A1's item. Q2 depicts the
query item, X1 copies its mask, V1 uses a different setup version, and N1
is blank. **No mark** produces no ranking. IDs, masks and setup versions
are generated controls. Different pixels do not establish independence.

The comparison uses intersection over union of marked pixels. Each example
can move up to six whole pixels per axis. The search keeps its full marked
area in the denominator, favours shorter translations on equal overlaps and
orders tied examples by view ID. Try **Spot cluster** at −8 px with shifts
enabled. Parallel lines rank first and trigger a warning. A high overlap
cannot identify a defect or estimate its probability.

This exercise has no upload path, learned representation or persistent library.

### Generated map retrieval

After **Generate synthetic demo**, expand **Visual retrieval · Generated maps**.
It runs the same [fixed-frame comparison](architecture.md#fixed-frame-retrieval-5g2)
as Reports on isolated generated grids. No saved inspection enters this exercise.

* **Earlier maps** compares a ring with a fainter copy, a displaced ring
  and a diagonal line. Choose B to see how movement reduces shared weight.
  Expand the exclusions to check a repeat part, weak map, exact copy and
  changed setup.
* **Close alternatives** leaves the comparison empty until you choose a
  part. A and B have nearly equal overlap.
* **Weak signal** and **Unknown pose** withhold the ranking entirely.

The generator defines the fixture coordinates. For
[saved maps](interface.md#visual-retrieval-5g2) an operator must verify
position independently. Independent evaluation on permitted data is pending.

### Generated study

Open **Retrieval evaluation · Generated study** and enable **Run synthetic
evaluation**. Inspect Q06 for a wrong leader and Q15 for an absent class.
Choose a gallery example to compare the two shapes and their shared
signal. Q13 and Q14 illustrate withheld results. See the [fixed protocol
and denominators](retrieval-evaluation.md). Rerunning the same examples
provides a software check only. No observation is added to the library.

For a separate spatial exercise, expand **Batch Intelligence · Synthetic
example**, switch on **Compare regional intensity** and trace **Top left**.
The flat pattern contributes zero to the average and cannot vote for a
peak. The repeated frame contributes to neither count.

## Capture diagnostics

On Windows, open **Demo**. If the card asks you to sign in, use your own
[diagnostics account](protocols/local-probe-api-v1.md#local-diagnostics-accounts).
**Single-user mode** means the station owner has not enabled sign-in.

- **Operator** opens the panel below. **Back to demo** keeps the session open.
- **Supervisor** can read the local log or check the independent history.
  Reading the local log alone cannot verify a separate copy.
- **Administrator** adds operators and supervisors and manages their access.
  Changing access ends the previous sessions at the next check.
  This role can also [archive activity](#archive-activity).

Check the ID and role displayed above the controls. Select **Sign out** before
handing over the keyboard. Leaving Demo signs you out. Sessions expire after
15 minutes. A failed sign-in clears the fields.

After a disruption, ask the supervisor or single user to
[verify history](#verify-history) before opening **Capture diagnostics**. If the generated demo is
open, save and export any reviews before choosing **Clear synthetic demo**.
The diagnostics screen uses its own generated checkerboards. It never uses a
camera, upload, model or review record.

1. Choose one condition or **All five conditions**. Each preview is a cropped
   detail of the 256 × 256 test pattern. A dash means no measured value.
2. Select **Run checks**. The first run creates a private local log. Watch
   each request advance and compare the latest result for each condition.
3. **Cancel checks** requests cancellation and stops the remaining sequence.
   A completed result stays final. Changing workspace or category also requests
   cancellation. Closing the browser alone may leave the sequence running.
4. Open **Request log** to see earlier attempts. **Refresh log** reads the
   original records without resubmitting. **Back to demo** leaves them intact.

| Pattern | Mean luma | Edge RMS |
|---|---:|---:|
| Reference | 128.00 | 44.63 |
| Dim light | 96.00 | 44.63 |
| Bright light | 160.00 | 44.63 |
| Defocus | 128.00 | 10.98 |
| Horizontal motion | 128.00 | 23.94 |

After **All five conditions**, open **Compare this sequence**. Each measured
row shows its difference from this sequence's reference and its own client
time. Dim and bright change luma by −32 and +32. Defocus and horizontal motion
reduce edge RMS by 33.65 and 20.69 respectively on these patterns. A missing
or unsuccessful measurement has no difference. An earlier success cannot
fill the gap. A single-condition run has no paired comparison.

Open **Frame preview and timing** after a run. Choose a pattern to see its
full 256 × 256 PNG, payload size and elapsed time for preparation, API
submission and waiting for the final status. Before a run, **Frame preview**
shows the patterns without submitting them. **Download timing JSON** exports
the current sequence without images or credentials. Timings include polling,
exclude listener startup and shutdown, and disappear on refresh or exit.
The sequence total sums confirmed request intervals and excludes gaps between
them. Missing or inconsistent timing records suppress the comparison and
download. The request log stays available for inspection.

Mean luma is brightness on a 0–255 scale. Edge RMS shows local contrast.
Its bar uses a 0–50 display scale for these patterns. Neither measurement is
an acceptance threshold. These checks do not validate a physical camera.

A failed or timed-out check ends the sequence. The [five-second limit](protocols/local-probe-api-v1.md#resource-limits)
starts when the service begins reserving a slot. Cleanup and the final
response can take longer. **Busy** means the service refused the request
without using a slot. **Not submitted** means the request was never sent.
**Unconfirmed** means its outcome needs checking. If a previous worker's
termination is uncertain, new checks remain blocked across logs.

### Review activity by account

In a [shared workspace](protocols/local-probe-api-v1.md#local-diagnostics-accounts),
sign in to **Demo** as a supervisor and switch on **Account activity**.
The latest five entries appear first. Timestamps use the station clock in UTC.

1. Select **Filter by account** to follow a particular operator and the
   automatic outcomes for that operator's requests. **Run requested** shows
   who submitted work. **Dispatch authorized** means execution was possible.
   Look for the separate **System** entry to see the outcome.
2. Select **All accounts**, then **Filter by request** to see a single
   request with the reviews that included it. An earlier review cannot
   cover work that happened later. A request to cancel can precede
   confirmation that cancellation finished.
3. Select a supervisor to see that account's checks and the number of
   records covered. **Review local log** reads local states. **Verify history**
   checks independent evidence. **Compare history** also checks a retained copy.

The private timeline is separate from the independent log. Earlier requests
can have unknown operators. If activity is unavailable, wait for the station
to finish any active work. If the problem persists, keep the original files
and follow the [failure guidance](protocols/local-probe-api-v1.md#storage-and-failure-handling).
Sign out when finished.

### Archive activity

On a signed-in Windows station, open **Demo → Capture diagnostics**.
The [station setup and recovery guide](protocols/local-probe-api-v1.md#activity-retention-and-archives)
covers private storage and the Windows profile needed to read the files.

1. As supervisor, check **Account activity**. Review the oldest live actions
   after 90 days or when 50 review slots remain. No automatic expiry applies.
   Sign out before another person uses the browser.
2. As administrator with the station idle, open **Activity retention** and
   select **Preview archive**. Check the file number, stored records and
   review slots to free. An initial journal binding can add one stored row
   beyond the visible actions. **Cancel preview** leaves everything in place.
3. Choose **Confirm archive** only when ready to keep every file. Wait for
   **Archive verified**. A move uses one of eight files and keeps the original
   request numbers. If confirmation fails, preserve all files for review.
4. Sign out. As supervisor, check **Verified archives** under **Account activity**
   for the administrator ID and time. Filter by account or request as usual.
   **Archive 1** marks actions from the first file. Live actions appear in
   the same timeline.

### Recognize a restored station

In **Demo → Capture diagnostics**, sign in and check the **Restored station**
notice. Compare the first 12 characters with the separately held backup
receipt. The UTC time indicates when the station was restored. The count
shows imported requests. These are previous results. A new check uses the
next available slot. Sign out to hide station details.

The administrator must reauthorize individual accounts. Have a supervisor
review the imported timeline and any audit evidence before new work.
If the count, receipt or activity differs, stop. Preserve the old and new
files. The [backup and recovery procedure](protocols/local-probe-api-v1.md#offline-backup-and-station-replacement)
runs in a private Windows console outside the browser.

### Recovery readiness (6A.19)

In **Demo → Capture diagnostics**, sign in as the diagnostics administrator
and open **Recovery readiness**. Check the free space for each location
without adding values from shared drives. The history check works even
before a recovery point is recorded. Missing, busy or inconsistent storage
can prevent verification. Preserve the originals for review.

Use **Refresh recovery status** to check the latest locally recorded
point against the live portable contents. The timestamp of an isolated
restore drill is shown separately. For a new check, follow the
[offline procedure](protocols/local-probe-api-v1.md#recovery-readiness-6a19).
Inspection data, backup keys and actual cutovers stay outside this panel.

### Verify history

For a synthetic workspace with [independent logging](protocols/local-probe-api-v1.md#independent-activity-log)
enabled from the beginning, stop submissions and let any active check finish.
Select **Verify history** on the **Demo** card before opening diagnostics.
If the panel is already open, use the same button beside **Refresh log**.
Opening or refreshing can mark an unfinished request as interrupted.
Verification leaves all the original records untouched.

| Message | What to do |
|---|---|
| **History consistent** | Check the last request number, pattern and state. A failed, cancelled or timed-out request can have consistent records. |
| **Unresolved request** | Preserve the originals. Ask the owner to confirm that the worker stopped. Do not retry. |
| **History not verified** | Follow the displayed guidance. Wait if another session is busy. Keep the original files together for review. |
| **No history yet** | The independent file is prepared and unused. If you expected previous records, check the original locations before proceeding. |

The result describes the last comparison. The panel retains the readings
it previously loaded. If another session added requests, use **Refresh log**
to load them after review. A match cannot identify a missing reply or lift
a recovery block. Starting a sequence, refreshing or leaving clears the
comparison. With independent logging off, verification is disabled.
[Owner verification](protocols/local-probe-api-v1.md#verify-the-original-workspace)
uses the same checks from the command line.

### Compare history

If the owner kept a separate copy of the synthetic event file, use the
[retained copy procedure](protocols/local-probe-api-v1.md#compare-with-a-retained-copy).
Start a dedicated app session with both the original audit directory and
`FACTORYVISION_PROBE_REFERENCE_DIR` set. On **Demo → Capture diagnostics**
choose **Compare history**. This mode replaces the controls for opening the
request log and starting diagnostics. It never creates or restores a copy.

**Exact match** covers the whole live history. **History extends the copy**
shows how many earlier events matched and how many later events lie outside
the copy. Check these counts against the owner's record. **Unresolved request**
still requires review, even with full coverage. On **History not verified**,
preserve the originals and follow the displayed guidance. Never retry a
request on the strength of a comparison.

The result is a snapshot. Click again to recheck. Leaving Demo clears it.
For normal diagnostics, use a separate launch without the reference setting
after the owner has reviewed any discrepancy. Keep the original audit
directory in use.

### After a lost reply

1. Stay in **Capture diagnostics**. Under **Storage and recovery**, note
   the original request number and condition. If configured, use **Verify history**
   first. Stop for owner review on unresolved or unverifiable evidence.
   Choose **Refresh log** to check the original request when safe.
2. **Log verified** identifies the result of that request. Check the
   request number if a newer reading appears for the same condition.
   A new run starts a separate sequence. No remaining step runs automatically.
3. If the link cannot be verified, keep the panel open for the local owner.
   A missing entry or another session's matching pattern cannot settle the
   outcome. The dashboard hides the unconfirmed reading. **Request log**
   still shows the slots present in the log.
4. For **Interrupted** or **Unconfirmed**, check whether dispatch was
   recorded. Even with no recorded dispatch the slot remains consumed.
   Preserve the files and follow the [owner procedure](protocols/local-probe-api-v1.md#review-a-lost-reply).
   Do not start over in a different tab or workspace.

### Local records

The [local API](protocols/local-probe-api-v1.md) stores condition, state,
dispatch possibility and successful readings under `.factoryvision/diagnostics`
in the application root. The log holds 64 lifetime slots, including failed
and cancelled reservations. When fewer than five remain, choose one condition.
A full log stays readable. There is no reset button. This log is independent
of inspection history, demo exports and scientific evidence.

The **Independent activity log** line shows the selected mode. **Off** uses
the standard local records. **Prepared** means the owner set up a separate
log for a new workspace. After binding, **Verified against this workspace**
means the two histories agree at the last check. On a mismatch, preserve
both sides and stop. Follow the [independent activity log procedure](protocols/local-probe-api-v1.md#independent-activity-log)
to inspect the separate record without starting any work.

The first **Run checks** for a new log saves a digest in
`.factoryvision-recovery` and a 32-byte [receipt in your Windows profile](protocols/local-probe-api-v1.md#continuity-after-restart).
Keep both workspace folders and the receipt intact. With the same profile
and launch path, a current receipt can detect an older workspace after
restarting. Opening an empty preview or refreshing creates no receipt.
Tabs also share a [check of earlier records](protocols/local-probe-api-v1.md#continuity-across-sessions).
If another session is busy, let it finish and refresh. Earlier verified logs
remain view-only. On missing or inconsistent records, stop and follow the
[recovery steps](protocols/local-probe-api-v1.md#workbench-recovery).
A digest cannot reconstruct a lost log.

## Verification

`tests/test_catalog_demo.py` tests identities, unavailable/verified separation,
determinism, invalid exports and no model calls. `tests/test_app.py` exercises
navigation, warnings, explicit generation, state resets and unavailable batches
with Streamlit AppTest. `scripts/smoke_installed.py` repeats asset-free workflows
from an installed wheel in an empty directory with network connections denied.
The synthetic debug configuration uses `scripts/debug_catalog_demo.py`.
`tests/test_pattern_demo.py` covers the generated retrieval exercise, including
exclusions, shift limits, ties, edge behaviour, overlay counts, follow-up flags
and separation from Human Review.

## Registry and historical evidence (5B)

Model Catalog now includes **Version and recorded provenance** for the selected
model, a metadata-only JSON download, and **Historical experiment evidence**
with category/status filters. Six registrations and their original availability
checks are preserved. Missing checkpoints disable real inference but do not hide
accepted historical evidence. Frozen pretrained extractors are components of
feature-memory and student methods, not newly trained models.

Cashew image/pixel AUROC and AP retain the model card's printed precision.
MetalParts values retain the packaged exploratory diagnostics and quantization
scope. PCB1/PCB2 show integrity status and missing metrics, never zero metrics.
Other endpoints and detailed training settings remain in downloadable model cards.
See [contracts and verification](milestone-5b-model-registry.md).
