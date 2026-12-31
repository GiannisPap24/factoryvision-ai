# Quality Control Research Report v1

The report projects the completed immutable `BatchReport` into scalar-only frozen
`ResearchReport`, `ModelInfo`, `Counts` and `ReportRow` objects. It does not import
Streamlit, load checkpoints, decode images or run inference. Model names, frozen
thresholds and artifact identities come from existing installed approved metadata.
This is an export contract, not a general JSON deserializer or a model registry.

[Manual cases](interface.md#manual-inspection-5g8) appear in their own
Reports section. Human observations never enter batch counts, anomaly
scores, model history or research exports.

## Workflow and lifecycle

Open Batch inspection, select a model, upload permitted JPEG/PNG images, confirm
permitted use and explicitly run. The report follows the processing summary.
Review issues, timings, provenance, scores and limitations before selecting
**Download research CSV** or **Download research JSON**. Both use in-memory bytes
cached only with that session's completed snapshot. Details, download clicks and
ordinary reruns do not infer again. Changing category, model, files, configured
limit, consent or clearing invalidates the relevant report state. Navigation
between Batch Inspection and Reports preserves the immutable snapshot and its
exports; leaving those two pages clears it. Returning from Reports exposes a
read-only retained batch until Clear batch starts a new selection.
Validation failure removes exports and requires clearing/retrying.

The existing maximum 20 images, 32 MiB accepted total, 8 MiB per image and decoded
image constraints remain. Streamlit receives uploads before aggregate validation;
this is not a hard HTTP transport memory limit. Owner mode has no login.
On an [enrolled station](interface.md#inspection-accounts-5g7), only supervisors can
export inspection files. Downloads are explicit browser saves, with no server
output files. Clearing releases references; it does not guarantee secure erasure
or remove copies already downloaded or retained by the browser.

## Saved run exports

**Reports → Inspection history → Export saved runs** produces separate
`inspection-history-v1` files. JSON groups model measurements by run. CSV
repeats the run ID, UTC time, category, workflow and processing counts on
each result row. Count each run once when summing those counts, especially
for Compare. Missing thresholds and flags are JSON null or empty CSV cells.
Use the full ID to distinguish similar prefixes. The scope field distinguishes
a single selection from a filtered group across all pages. The app checks
membership and validates the selected records together in a read transaction.
No images, filenames, maps or notes are included. Keep copies private.
These files cannot restore a session or replace the batch research report.

## Comparing earlier scores

[Defect Memory](interface.md#defect-memory-with-earlier-inspections) compares
individual scores across workflows when the product category, registered
model ID, artifact SHA-256 and frozen threshold all agree. Missing MetalParts
thresholds and flags stay unavailable. The comparison of *whole runs* in
Inspection history still requires matching workflows and complete model sets.

- Local history uses the UTC save time. An active search uses the publication
  time of the current result even when saving is paused. The current run and
  any equal or later times are excluded.
- Review files use the latest saved revision for each input and model.
  A reference file uses that result's review time. An active result uses
  the time its review first opened. Earlier means reviewed earlier. The
  files cannot establish capture or execution order. Pending results,
  including resets, and the entire reference inspection ID are excluded.
  The optional follow-up filter applies before ranking.
- Each ID contributes the eligible input with the smallest absolute score
  difference, using the decimal scores before display rounding. Within a tie,
  the first input number wins. Across IDs, ties use the latest timestamp,
  then ascending full ID. Larger batches have more chances for a close score.
  The interface reports exclusions by reading, counting each once.

Run IDs and Human Review IDs are assigned separately. Never join these
sources by a score, ordinal or timestamp. The same part may appear under
several IDs. Review files are unsigned. The displayed decisions are local
observations and cannot validate a prediction. No comparison changes a
review, flag, threshold, model, research report or export.

## Additional views outside the export contract

**Batch Intelligence · Peak locations** appears in a validated batch summary.
Within the batch's single model, it groups inspected images by both original
and raw map dimensions. Each raw map is split into thirds by pixel centre on
each axis. A frame contributes one vote when all global maxima are in one
cell. Flat maps, maxima spanning cells, nonfinite values or a side smaller
than three pixels give no vote. Entries lacking spatial results are shown
separately. Within each group, only the first occurrence of identical decoded
RGB bytes is considered, even if its map is ambiguous. A session-local SHA-256
digest supports that check. The compact summary keeps no additional raw map.

The grid requires at least two counted frames. Percentages divide cell counts
by counted frames, independently rounded. Each vote describes a location in
the frame regardless of threshold. Repeated shots of one item can differ in
pixels. These counts establish neither physical independence nor a defect
rate. The digest and grid are excluded from downloads.

Open **Frame contributions** under a size group to see which input supplied
each vote. A duplicate points to the first matching input in that group.
Ambiguous maps and duplicates stay visible even when the group has too few
votes for a grid. If the largest cell count reaches two, the summary names
every cell tied at that count. Under **Image evidence**, use **Filter by frame
region** to find the corresponding previews by region, input size and map size.
Duplicate frames and ambiguous maps have their own options. The filter appears
for multiple scored inputs with at least one spatial summary. **All scored
inputs** restores the original list. The selected image follows the same
input ID in Human review. Jumping to a review outside the visible subset
clears the region filter. Batch totals, saved decisions and exports remain
unchanged. No additional inspection runs.

### Regional intensity (5H)

In the same group, switch on **Compare regional intensity**. Each validated
batch has a single method and artifact. The app computes the arithmetic
mean of the original map values in each of the same nine cells before
display scaling or quantization. It keeps nine numbers per frame in session.
The table averages each cell across distinct frames with equal weight.
It requires at least two usable frames and reports excluded duplicates
and unavailable values. Flat and tied maps can supply useful intensities
without a peak vote. Negative, nonfinite or undersized maps contribute
no intensity. The first occurrence of identical RGB pixels takes precedence
even if its response is unavailable.

Use **Trace a region** to check the original input IDs and values in that
average. Compare only within a single method and geometry group. The result
uses frame coordinates. It does not show alignment, independent items,
defect frequency or cross-batch recurrence. No additional image, digest or
per-region number enters the report exports or visual store.

### Recurrence by production lot (5H.1)

In **Reports → Compare production lots**, a supervisor or local owner can
compare two production lots from retained visual memory. This uses the
existing 64 × 64 relative maps. No new inspection is run. The report
does not reconstruct the raw maps or load original crops.

1. Choose one product, station, line, view, setup number, input source,
   category, model and artifact with matching original frame and map
   dimensions. A choice appears only when at least two lots share it.
   Check the acquisition records separately for fixture, scale and lighting.
2. Review **View coverage and exclusions**. Cases without production codes
   cannot enter a lot. Conflicts between anonymous part numbers, product
   identities or shared inspection inputs exclude the affected items. The
   earliest compatible view of each product, lot and serial is the only
   candidate, with case ID breaking timestamp ties. A later view cannot
   replace a missing registration or ambiguous response.
3. For each eligible item use the original setup sheet or fixture record
   to locate the same two opposite part landmarks, measured in percentages
   of the original frame. Set both ranges and confirm **Register view**.
   Use the entire frame only if the physical references coincide with its
   boundaries. The rectangle must cover at least 15% on both axes.
   This registration handles translation and axis scaling only. Skip
   missing landmarks, rotations, reflections, perspective or changed views.
   Keep the selection independent of the model peak and defect crop.
4. Verify that the items are physically distinct. Codes alone cannot prove
   this. Registration is session-only. Closing the analysis, changing its
   selection, leaving Reports or a change to the inventory clears it.
5. The comparison uses the centres of all maximum-valued compact map
   pixels. Each must lie within the marked rectangle and all must fall in
   one of its nine equal cells. Flat maps, maxima outside the rectangle
   and ties across cells have separate exclusions. A lot needs at least
   two counted items before the grids appear. Review the counted fraction
   per lot, then read the percentages among those counted. A shared region
   has at least two counted items in each lot. **Trace counted items**
   provides the source case ID for product search.

Quantization and resizing can change a peak or create ties. These are
descriptive locations in selected cases. They cannot establish production
rates, causation, verified defects or generalization to independent data.

### Manual surface analytics

The [surface heatmap](interface.md#defect-analytics-and-spatial-heatmaps)
summarizes retained manual plate inspections. It uses no model scores.
Each group shares one setup, including the image source, dimensions,
inspection area, light angle and quality limits. Linked groups also share
product, line, station and view. Verify physical alignment separately.

- Within a linked group, the earliest retained case for each product,
  lot and serial takes precedence across shifts. A later inspection cannot
  substitute for an unresolved, unmarked or expired first observation.
  The case history lasts 90 days. The lines expire with their crops at
  30 days. Reopening the report can therefore change historical counts.
- The mapped baseline counts assessable first inspections with a live
  line before applying filters. Unlinked groups count inspections only.
  The baseline includes inspections whose locations were later disputed.
  Matching inspections have at least one included line. Each matching
  line counts separately in the type and provisional severity tables.
  Missing assessments appear as **Undetermined**. A location review does
  not establish defect type or severity. Differing or unverifiable
  locations contribute no findings. Pending locations count by default.
- Each cell counts distinct mapped inspections with a matching line
  midpoint in that zone. A part can contribute in several zones. Do not
  sum cells to obtain a part total. The five colour bands represent zero,
  positive shares below 25%, 25% to below 50%, 50% to below 75% and 75%
  or more. Repetition starts at two inspections, without a significance test.
- Weeks start on Monday using the UTC save date. The fraction counts
  matching inspections over mapped inspections in each week. A zero
  numerator means no match. **No data** means no baseline for that lot
  in that week. Weeks missing from both lots are omitted. Boundary weeks
  may be partial.

Selection, marking practice and retention affect all comparisons. These
shares cannot estimate a production defect rate, prove a cause or justify
automatic rejection. The report adds no fields to exports.

### Early warning rules

The [surface warning view](interface.md#surface-patterns-and-early-warnings)
uses the same 30-day traces, setup, eligibility and filters as the maps.
It requires production codes and a current alignment confirmation. A tie
for the earliest retained save time of one item excludes that item from
both views. Its other inspections still count as repeats.

Within each selected lot, take the latest five mapped items in save order
and, if available, the five immediately before them. Do this before
applying the type, provisional severity and supervisor filters. Different
lots never fill gaps in each other's groups. A tie in save time across a
cutoff makes that group and any earlier comparison unavailable. An
incomplete group differs from a complete group with zero matches.

Each item contributes at most once to each combination of zone and finding
type. These initial limits are exploratory and have no statistical or
production acceptance claim.

| Signal | Trigger for the same type and zone |
|---|---|
| Concentration | At least 3 of the latest 5 mapped items in one lot. |
| Increase | Concentration plus at least 2 more matching items than in the previous 5. |
| Across lots | At least 2 of the latest 5 mapped items in each of at least two selected lots. |

With the supervisor filter, only matching location reviews contribute
to the numerator. For the increase check, add earlier pending-only items
to the earlier count as a conservative comparison. For example, 3/5
against 0/5 with two earlier items pending could become 3/5 against 2/5.
Show concentration and withhold the increase. An item with a matched and
a pending trace for the pattern contributes only once as matched.

Count one warning per lot, type and zone. Increase takes precedence over
concentration in the label. Cross-lot recurrence can appear alongside
either. Warnings can change as observations expire, reviews arrive or
filters change. No alert history, delivery service or decision is created.

### Manual metal PDF

This [separate download](interface.md#metal-quality-report-and-inspection-record)
is a snapshot of one retained matte aluminium case. Both pages are marked
unsigned draft. Their reference uses the first 20 uppercase hex characters
of SHA-256 over ASCII `fv-metal-v1.9/{key}/{version}`, grouped in fives
after `FV-`. Use it to compare a copy to the displayed revision. It stays
the same across languages and changes on a new revision. It cannot prove
authenticity, current validity, part identity or reviewer authority.

- Page one shows the human outcome, first and optional second observations
  with UTC times, frame dimensions, source, inspection area and presence
  of a production link. A second observation concerns the primary region.
  Agreement alone cannot authorize release.
- Up to five numbered lines use the same path geometry and midpoint as
  the map. X and Y are percentages of the inspection area from its upper
  left. A mark at the crop boundary may continue outside it. A missing
  trace is inconclusive. The report distinguishes the case observation
  from provisional line severity, its basis and each location check.
- Length uses original image pixels. An operator-verified pair of axis
  spans enables a planar estimate in mm for that view only. Positive
  lengths below 0.001 mm display as `<0.001 mm` in English. Greek uses a
  decimal comma. A dash means no physical estimate. Display precision
  does not establish accuracy.
- Page two lists stored image warnings and any reinspection of the primary
  region. It leaves space for part and lot, criteria and revision, decision,
  reasoning, follow-up, reviewer, role, date and signature. Review unresolved
  items on the station. The document has no electronic approval or signature.

With V1.10 active, page two shows the station rule number and current
human action, or indicates that there is no current decision. A new rule or
case edit invalidates a prepared download. Check the current record in
[Quality history](interface.md#inspection-workflow-and-quality-rules).
The instruction code, concession reference and historical actions stay on
the station. The PDF remains an unsigned draft even after area approval.

The report excludes images, raw identifiers, production codes, account names,
notes, causes, warnings about other items, and model outputs. No image
measurements are reconstructed from a retained thumbnail. Downloaded copies
fall outside [station retention](../SECURITY.md).

### Cost simulator

**Cost simulator · Hypothetical shift** in Reports works with or without a
batch. Enter shift volume, defective percentage, two conditional error rates
and two unit costs in euros. Expected misses equal defective volume times the
miss rate. Expected false alarms equal good volume times the false alarm rate.
Each expected count is multiplied by its own unit cost before summing. The
one-percentage-point sensitivity holds the other inputs fixed. For example,
1,000 items with 2% defects, 10% misses and 1% false alarms give 2 expected
misses and 9.8 expected false alarms. At €50 and €2 respectively this totals
€119.60. All inputs are hypothetical and independent of research results,
reviews, model selection, frozen thresholds and the research exports.

Select **Compare with a second scenario** to change the two error rates for
B while keeping all other assumptions from A. At 5% misses and 2% false
alarms, B costs €89.20 in the example, €30.40 below A. For B to stay within
A's total at that miss rate, its false alarm rate can be at most 3.55% in
0.01 percentage point steps. The simulator divides the amount left after
misses by the cost of flagging all good items, then rounds the percentage
down to the available step. If misses alone exceed the budget there is no
feasible rate. If the remaining budget covers all good items, including
when their count or cost is zero, every rate fits. Comparisons use unrounded
amounts. Monetary values on screen are rounded to cents.

The optional `hypothetical-shift-v1` JSON records decimal strings for
assumptions, expected counts, amounts, the signed B minus A difference and
the upper rate (null when infeasible). It contains no inspection data.
Enable **Vary the defective share** to see where B costs at most as much as A
as the assumed defective share changes. Both scenarios keep their error rates
and use the same volume and unit costs. The difference is linear in that share.
The table includes 0%, 100%, the current assumption and, if the ordering changes,
the adjacent 0.01 percentage point steps on either side. For the example above,
B costs more at 0.79% and less at 0.80%. Exact ties qualify. Compare unrounded
totals even if both displayed amounts round to the same cent. The separate
`hypothetical-prevalence-v1` JSON includes the baseline and these sample points.
Treat these numbers as hypothetical arithmetic only.

### Rate ranges (5I)

After enabling **Compare with a second scenario**, turn on **Stress-test
the assumed rates**. Enter symmetric margins in percentage points for the
defective share, miss rates and false alarm rates. Rates stop at 0% and
100%. Both scenarios share one defective percentage. The four error
rates can vary independently, with the same margin for a given type of
error. Unit costs and shift volume stay fixed.

The difference B minus A is linear in each of these five percentages
when the other four are fixed. Checking all 32 endpoint combinations
therefore gives both extremes, including ties. Each extreme shows one
set of assumptions that attains it. With the default margins of 1, 1
and 0.5 points, B ranges from €105.00 less to €24.60 more per shift.
The ordering can change even though the baseline favours B.

**Download rate ranges JSON** creates a separate
`hypothetical-rate-ranges-v1` document containing the baseline, margins,
two endpoint scenarios and conclusion. This is hypothetical sensitivity
analysis. The ranges have no assigned probability or confidence level.

### Review capacity (5I)

In **Reports → Cost simulator**, select **Compare with a second scenario**
and **Check review capacity**. Enter the number of reviewers, minutes each
can spend reviewing during the shift and seconds to handle one alert. Both
scenarios use these same resources and the baseline rates, even if the
rate ranges are open. This exercise reads no inspection or review history.

Each flagged item takes one complete review. Expected alerts equal defective
items minus misses plus false alarms. Divide the seconds available to each
person by seconds per alert, round down and then multiply by the number of
reviewers. Two reviewers with a minute each can finish two 40-second checks.
They cannot combine their unused seconds to finish a third.

The line on each bar marks this capacity. The signed difference uses
unrounded mean demand. Equality fits. To size a common time budget, divide
mean alerts equally among reviewers, round up to whole checks per person,
multiply by seconds per alert and round up to whole minutes. This assumes
work can be distributed evenly. A large workload may require more time
than a shift provides.

With one reviewer, 15 minutes and 30 seconds per alert, capacity is 30.
A averages 18 flagged defects and 9.8 false alarms, or 27.8 reviews.
B averages 19 and 19.6, or 38.6 reviews. B costs €30.40 less in errors
but requires 20 minutes to cover the mean, compared with 14 for A.
Actual arrivals, queues and staffing costs are outside this calculation.

**Download review capacity JSON** saves a separate
`hypothetical-review-capacity-v1` document with the baseline, inputs,
capacity, expected counts, signed demand minus capacity and minutes needed.
Turning off the comparison clears the controls. Existing costs, research
reports and other downloads stay unchanged.

### Timed reviews (5I)

In **Reports → Statistics → Cost simulator**, select **Compare with a second
scenario**, **Check review capacity** and **Use timed reviews**.
Enter 2–100 complete review times as integers from 1 to 3600 seconds, separated
by spaces or new lines. Use up to 1024 characters without leading zeros,
commas or names. Apply with Ctrl+Enter or leave the field. Empty or invalid
entries hide the capacity result and its download. The manual estimate is
inactive while this mode is on.

Choose one rule for both scenarios. **Mean rounded up** uses the sum divided
by the count, rounded up to whole seconds. **90th percentile** uses the
observation in position ceil(0.9 × count) in ascending order, starting at
position one. With fewer than ten observations this is the maximum.
Outliers can make a mean larger than the 90th percentile. Neither rule
predicts queue delays or guarantees a service level.

With one reviewer and 15 minutes, enter `18 24 31 27 45`. The mean is
29 seconds and gives 31 whole reviews. The 90th percentile is 45 seconds
and gives 20. This example uses synthetic durations. For field observations
follow the [supervised trial checklist](protocols/workflow-trials.md).

**Clear review times** empties the field and resets the rule. Switching
off timed reviews returns to the manual estimate. Leaving the report section
discards the sample. No history is read or written. **Download timed capacity
JSON** uses `hypothetical-timed-review-capacity-v1` with the same scenario
fields and a timing summary including count, rounded mean, nearest-rank
percentile and chosen basis. It omits the full list. The percentile is an
actual submitted value, so sharing small samples can disclose a duration.

**Ελληνικά** — Στις Αναφορές, άνοιξε τα Στατιστικά και την Προσομοίωση
κόστους. Ενεργοποίησε τη σύγκριση, τον έλεγχο δυναμικότητας και τη χρήση
χρονομετρημένων αξιολογήσεων. Βάλε μόνο χρόνους σε δευτερόλεπτα, χωρίς
ονόματα ή κωδικούς. Επίλεξε μέσο χρόνο ή 90ό εκατοστημόριο.

## JSON schema

UTF-8, fixed insertion order, two-space indentation and final LF. No timestamp is
included. `schema_version` is integer `1`; unsupported versions are rejected.
Changes to field types or meanings require a new schema version and compatibility
tests. `report_id` is `fvr1-` plus SHA-256 of the exact canonical v1 JSON document
without the `report_id` field. `batch_id` is the existing batch execution identity.
A [production lot](interface.md#product-traceability-5g9) may span
several executions. A single batch can cover multiple lots. Traceability
fields and the saving account stay in local records. The trace links do
not enter batch report identities, history exports or Human Review files.

The same frozen snapshot produces identical bytes. Timings distinguish separate
executions, even when their inputs and batch identities match. Neither identifier
is a cryptographic signature, authenticity proof or globally unique event ID.

| Field | Type and meaning |
|---|---|
| report_id, producer, batch_id, category | Strings; producer is FactoryVision AI, category is cashew or metalparts |
| schema_version | Integer 1 |
| model | model_id/category/name/score_label/scientific_status strings; registered_artifact_sha256 and catalog_sha256 lowercase 64-character hex; artifact_version `sha256:<registered digest>`; frozen_threshold number or null; observed_artifact_sha256 registered digest only when at least one successful row exists, otherwise null |
| execution_status | completed, completed_with_issues or stopped |
| summary | Integer selected, accepted, rejected, inspected, failed and skipped counts |
| timing | batch_duration_ms number; inference_sum_ms, inference_median_ms, inference_min_ms, inference_max_ms number or null when no success; scope string |
| rows | Ordered array of 1–20 scalar row objects described below |
| limitations | Array of fixed scientific limitation strings |

Each row has image_id (`Image 001` onwards in submitted order), status (inspected,
rejected, failed, skipped), score, threshold, research_anomaly_flag, inference_ms,
adapter_total_ms, artifact_sha256, error_code, interpretation and error_message.
Scores/timings are finite nonnegative numbers when inspected, otherwise null.
Threshold/flag are the existing frozen Cashew number and strict boolean
`score > threshold`; both are null for MetalParts and unsuccessful rows.
artifact_sha256 is the verified successful artifact digest or null. Success errors
are null. Other errors are fixed categories/messages: input_rejected,
inference_failed and execution_unavailable. Arbitrary original exception text is
discarded, including fatal exception text.

Accepted means upload validation passed, not product acceptance. Accepted equals
inspected + failed + skipped; selected equals accepted + rejected. A stopped batch
may contain successes before interruption. No success may follow a skipped image.
All failed/rejected/skipped predictions and durations stay null, never zero.
`inference_sum_ms` refers only to successful images; it is not total batch time.
Batch duration includes verification, decoding, inference and display preparation,
but excludes upload, initial preview, report/export creation and browser rendering.

Validation checks versions, exact supported metadata, hashes, row ordering,
1–20 bounds, count/status consistency, finite numeric types (booleans rejected as
numbers), nonnegative timings, adapter duration >= inference duration, batch duration
>= sum of successful adapter durations, frozen threshold and decision semantics,
artifact identity and nullable failure states. Export validates again. Python JSON
uses `allow_nan=False`; no arbitrary object serialization is used.

## CSV schema and spreadsheet security

UTF-8 without BOM; comma delimiter, every field quoted, CRLF records. One record
per submitted image, including rejected/failed/skipped images. Stable column order:

```text
schema_version,report_id,batch_id,category,model_id,model_name,artifact_version,registered_artifact_sha256,catalog_sha256,scientific_status,execution_status,selected,accepted,rejected,inspected,failed,skipped,batch_duration_ms,image_id,status,score_label,score,threshold,research_anomaly_flag,interpretation,inference_ms,adapter_total_ms,observed_artifact_sha256,error_code,error_message,limitations,timing_scope
```

Common provenance/counts/timing/limitations repeat on every row. Missing values
are literal `null`, booleans `true`/`false`. Numeric `repr` preserves round-trip
precision rather than rounding to UI precision. CSV observed_artifact_sha256 is
per-row. Full JSON additionally includes the aggregate inference statistics and
the registered frozen threshold even when every row failed.

No user filenames or free-form user/error text are exported. All strings derive
from approved metadata, fixed text, checked hashes and positional IDs. As defense
in depth, every data cell passes a guard: text whose NFKC-normalized, whitespace-
stripped prefix is `=`, `+`, `-` or `@`, or which contains any Unicode control/format
character, gets a literal `[text] ` prefix. This includes tabs, line breaks, NUL,
BOM and fullwidth formula characters. Quotes, commas and Unicode are escaped by
the standard CSV writer; risky text is deliberately visibly marked. No executable
formula is generated. This does not claim protection after arbitrary downstream
rewriting or removal of the prefix. Quoting alone is insufficient, as explained
by [OWASP CSV Injection](https://community.owasp.org/attacks/CSV_Injection).

## Privacy and scientific interpretation

Exports contain no original filenames, paths, input fingerprints, pixels, maps,
EXIF, model-weight contents, tracebacks or credentials. They contain opaque IDs,
model artifact/catalog digests and scalar research results. The UI uses ordinary
Streamlit text/table rendering, never unsafe HTML for report content. No new
network calls, telemetry, background jobs, services or persistence are introduced.
Installed metadata is reread only for validation; no dataset payload is opened.
Bytes are prepared eagerly and download buttons use `on_click="ignore"`, supported
by [Streamlit's download API](https://docs.streamlit.io/develop/api-reference/widgets/st.download_button).
The research report uses no callable deferred generation or thread-based export job.

Cashew remains historical research on an observed official test set. Frozen
threshold flags are not certified industrial PASS/FAIL. Feature-memory and
student-teacher independent defect accuracy is not established. MetalParts remains
exploratory source-domain diagnostics with continuous scores only; target-domain
independent evaluation is NOT CLEARED. PCB1 remains BLOCKED and PCB2 INCONCLUSIVE.
Scores are not probabilities and unrelated scales are not combined. Low scores
do not establish defect absence. The research report has no PDF export.
